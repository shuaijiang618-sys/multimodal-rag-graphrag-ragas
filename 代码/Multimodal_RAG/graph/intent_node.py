"""Intent classification node (Plan D8–D10, D18, D20)."""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable

from langchain_core.runnables import RunnableConfig

from graph.all_router import normalize_intent, resolve_routed_intent
from utils.langfuse_tracing import set_span_attributes
from utils.settings import get_settings

log = logging.getLogger(__name__)

_INTENT_JSON_RE = re.compile(r"\{[\s\S]*\}")

# Test injection hook (module-level)
_classifier_override: Optional["IntentClassifier"] = None


def set_intent_classifier(classifier: Optional["IntentClassifier"]) -> None:
    """Inject Fake/custom classifier for tests; None restores default."""
    global _classifier_override
    _classifier_override = classifier


@dataclass
class IntentResult:
    intent: str
    confidence: float
    slots: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class IntentClassifier(Protocol):
    def classify(self, state: dict[str, Any], config: RunnableConfig | None = None) -> IntentResult:
        ...


class FakeIntentClassifier:
    """Deterministic classifier for tests."""

    def __init__(
        self,
        result: IntentResult | None = None,
        *,
        error: Exception | None = None,
    ):
        self._result = result or IntentResult(intent="kb_qa", confidence=0.9, slots={})
        self._error = error

    def classify(self, state: dict[str, Any], config: RunnableConfig | None = None) -> IntentResult:
        if self._error is not None:
            raise self._error
        return self._result


class LlmIntentClassifier:
    """Production classifier: multimodal if image present, else text LLM."""

    _SYSTEM = (
        "你是意图分类器。仅输出一个 JSON 对象，字段："
        'intent(string)、confidence(0~1 float)、slots(object)。'
        "intent 取自："
        "chitchat, kb_qa, image_search, clarify, refuse, web_fallback, multi_hop, ops_ingest。"
        "不要输出其它文字。"
    )

    def classify(self, state: dict[str, Any], config: RunnableConfig | None = None) -> IntentResult:
        from utils.capability_registry import llm_registry

        text = state.get("input_text") or ""
        image = state.get("input_image")
        has_image = bool(image)
        llm = (
            llm_registry.resolve("llm.multimodal")
            if has_image
            else llm_registry.resolve("llm.text")
        )

        if has_image and text:
            user_content: Any = [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": image}},
            ]
        elif has_image:
            user_content = [
                {"type": "text", "text": "请根据图片判断用户意图。"},
                {"type": "image_url", "image_url": {"url": image}},
            ]
        else:
            user_content = text or "（空输入）"

        from langchain_core.messages import HumanMessage, SystemMessage

        messages = [
            SystemMessage(content=self._SYSTEM),
            HumanMessage(content=user_content),
        ]
        settings = get_settings()
        timeout_s = max(settings.intent_timeout_ms / 1000.0, 0.001)

        def _invoke():
            from my_llm import invoke_llm_resilient

            return invoke_llm_resilient(llm, messages)

        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_invoke)
            try:
                resp = fut.result(timeout=timeout_s)
            except FuturesTimeout as e:
                raise TimeoutError(f"intent classify timeout {settings.intent_timeout_ms}ms") from e

        raw = getattr(resp, "content", resp)
        if isinstance(raw, list):
            parts = []
            for item in raw:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(item.get("text", ""))
                else:
                    parts.append(str(item))
            raw = "".join(parts)
        return _parse_intent_payload(str(raw))


def _parse_intent_payload(raw: str) -> IntentResult:
    m = _INTENT_JSON_RE.search(raw)
    if not m:
        raise ValueError("intent response missing JSON object")
    data = json.loads(m.group(0))
    if isinstance(data, list):
        # D20: take max confidence
        if not data:
            raise ValueError("empty intent list")
        best = max(data, key=lambda x: float(x.get("confidence", 0) or 0))
        data = best
    if not isinstance(data, dict):
        raise ValueError("intent JSON must be object")
    intent = data.get("intent")
    if intent is None or str(intent).strip() == "":
        raise ValueError("missing intent field")
    conf = float(data.get("confidence", 0) or 0)
    slots = data.get("slots") or {}
    if not isinstance(slots, dict):
        slots = {}
    return IntentResult(intent=str(intent).strip(), confidence=conf, slots=slots)


def _default_classifier() -> IntentClassifier:
    if _classifier_override is not None:
        return _classifier_override
    return LlmIntentClassifier()


def intent_node(state: dict[str, Any], config: RunnableConfig = None) -> dict[str, Any]:  # type: ignore[assignment]
    settings = get_settings()
    threshold = settings.intent_confidence_threshold

    # D9: only_image short-circuit
    if state.get("input_type") == "only_image":
        intent = "image_search"
        confidence = 1.0
        slots: dict[str, Any] = {}
        routed = resolve_routed_intent(intent, confidence, threshold)
        set_span_attributes({"intent": intent, "intent_confidence": confidence})
        return {
            "intent": intent,
            "intent_confidence": confidence,
            "intent_slots": slots,
            "intent_routed": routed,
        }

    try:
        classifier = _default_classifier()
        result = classifier.classify(state, config)
        # D20 already handled in parser for lists; also clamp if Fake returns list-like via intent
        intent = normalize_intent(result.intent)
        # Keep raw intent from classifier before normalize for state.intent?
        # Plan D6: do NOT rewrite original intent on confidence gate.
        # D5 normalize is for routing; Spec AC-I2 writes intent from classifier.
        # Plan: intent_node writes intent after normalize for unknown→clarify with conf=0?
        # D5: 未知/非法→clarify 且 confidence=0 — apply when normalize changes unknown
        raw_intent = str(result.intent).strip()
        confidence = float(result.confidence)
        slots = dict(result.slots or {})
        if raw_intent not in (
            "chitchat",
            "kb_qa",
            "image_search",
            "clarify",
            "refuse",
            "web_fallback",
            "multi_hop",
            "ops_ingest",
        ):
            intent = "clarify"
            confidence = 0.0
        else:
            # Store pre-normalize canonical aliases as-is for multi_hop/ops (D6 keeps original)
            intent = raw_intent
        routed = resolve_routed_intent(intent, confidence, threshold)
        set_span_attributes({"intent": intent, "intent_confidence": confidence})
        return {
            "intent": intent,
            "intent_confidence": confidence,
            "intent_slots": slots,
            "intent_routed": routed,
        }
    except Exception as e:
        log.warning("[intent-degraded] classify failed: %s", e)
        intent = "clarify"
        confidence = 0.0
        slots = {}
        routed = resolve_routed_intent(intent, confidence, threshold)
        set_span_attributes({"intent": intent, "intent_confidence": confidence})
        return {
            "intent": intent,
            "intent_confidence": confidence,
            "intent_slots": slots,
            "intent_routed": routed,
        }
