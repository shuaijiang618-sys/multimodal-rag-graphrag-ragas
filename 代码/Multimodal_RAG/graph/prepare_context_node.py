"""Prepare short-context: summarize overflow + trim messages (Plan D10–D15)."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any, Optional, Protocol, runtime_checkable

from langchain_core.messages import HumanMessage, RemoveMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.message import REMOVE_ALL_MESSAGES

from utils.context_budget import count_turns, pack_short_context, split_window, truncate_summary
from utils.langfuse_tracing import set_span_attributes
from utils.settings import get_settings

log = logging.getLogger(__name__)

_summarizer_override: Optional["ContextSummarizer"] = None


def set_context_summarizer(summarizer: Optional["ContextSummarizer"]) -> None:
    global _summarizer_override
    _summarizer_override = summarizer


@runtime_checkable
class ContextSummarizer(Protocol):
    def summarize(self, overflow_messages: list[Any], prior_summary: str | None) -> str:
        ...


class FakeContextSummarizer:
    def __init__(self, text: str = "fake-summary", *, error: Exception | None = None):
        self._text = text
        self._error = error
        self.calls = 0

    def summarize(self, overflow_messages: list[Any], prior_summary: str | None) -> str:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return self._text


class LlmContextSummarizer:
    def summarize(self, overflow_messages: list[Any], prior_summary: str | None) -> str:
        from utils.capability_registry import llm_registry

        parts = []
        if prior_summary:
            parts.append(f"已有摘要：{prior_summary}")
        for m in overflow_messages:
            role = getattr(m, "type", m.__class__.__name__)
            content = getattr(m, "content", str(m))
            if isinstance(content, list):
                content = str(content)
            parts.append(f"{role}: {content}")
        blob = "\n".join(parts)
        messages = [
            SystemMessage(content="请将以下较早对话压缩为简短中文摘要，保留关键事实与约定，不要编造。"),
            HumanMessage(content=blob),
        ]
        settings = get_settings()
        timeout_s = max(settings.ctx_summary_timeout_ms / 1000.0, 0.001)
        llm = llm_registry.resolve("llm.text")

        def _invoke():
            from my_llm import invoke_llm_resilient

            return invoke_llm_resilient(llm, messages)

        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(_invoke)
            try:
                resp = fut.result(timeout=timeout_s)
            except FuturesTimeout as e:
                raise TimeoutError(f"ctx summary timeout {settings.ctx_summary_timeout_ms}ms") from e
        raw = getattr(resp, "content", resp)
        return str(raw)


def _default_summarizer() -> ContextSummarizer:
    if _summarizer_override is not None:
        return _summarizer_override
    return LlmContextSummarizer()


def prepare_context_node(state: dict[str, Any], config: RunnableConfig = None) -> dict[str, Any]:  # type: ignore[assignment]
    settings = get_settings()
    n = settings.ctx_window_turns
    max_chars = settings.ctx_summary_max_chars
    messages = list(state.get("messages") or [])
    prior_summary = state.get("session_summary")

    turns = count_turns(messages)
    def _replace_messages(packed: list[Any]) -> list[Any]:
        # MessagesState uses add_messages; must clear then set packed (Plan D11).
        return [RemoveMessage(id=REMOVE_ALL_MESSAGES), *packed]

    if turns <= n:
        packed = pack_short_context(messages, prior_summary if prior_summary else None, n)
        set_span_attributes({"ctx_budget_applied": True, "ctx_window_turns": n})
        return {
            "messages": _replace_messages(packed),
            "session_summary": prior_summary,
            "ctx_budget_applied": True,
        }

    overflow, _recent = split_window(messages, n)
    summary = prior_summary
    try:
        summarizer = _default_summarizer()
        raw = summarizer.summarize(overflow, prior_summary)
        raw = (raw or "").strip()
        if not raw:
            raise ValueError("empty summary")
        summary = truncate_summary(raw, max_chars)
        log.info("[ctx-summary] summarized overflow turns=%s", turns - n)
    except Exception as e:
        log.warning("[ctx-summary-degraded] summarize failed: %s", e)
        # keep prior summary if any
        summary = prior_summary

    packed = pack_short_context(messages, summary, n)
    set_span_attributes({
        "ctx_budget_applied": True,
        "ctx_window_turns": n,
        "ctx_has_summary": bool(summary),
    })
    return {
        "messages": _replace_messages(packed),
        "session_summary": summary,
        "ctx_budget_applied": True,
    }
