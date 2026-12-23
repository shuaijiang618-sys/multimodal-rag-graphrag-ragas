"""T04: intent/prepare LLM via registry (Plan D9c)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_intent_source_uses_llm_registry():
    src = (ROOT / "graph" / "intent_node.py").read_text(encoding="utf-8")
    assert 'llm_registry.resolve("llm.text")' in src
    assert 'llm_registry.resolve("llm.multimodal")' in src
    # production classifier must not call get_llm()/get_multimodal_llm() directly
    body = src.split("class LlmIntentClassifier", 1)[1]
    assert "get_llm()" not in body
    assert "get_multimodal_llm()" not in body


def test_prepare_source_uses_llm_registry():
    src = (ROOT / "graph" / "prepare_context_node.py").read_text(encoding="utf-8")
    assert 'llm_registry.resolve("llm.text")' in src
    body = src.split("class LlmContextSummarizer", 1)[1].split("def _default_summarizer", 1)[0]
    assert "get_llm()" not in body


def test_intent_classify_resolves_text_llm(monkeypatch):
    from utils.capability_registry import llm_registry, reset_all_for_tests
    from graph.intent_node import LlmIntentClassifier

    reset_all_for_tests()
    seen = {}
    fake_llm = MagicMock(name="text_llm")

    def _factory():
        seen["llm"] = fake_llm
        return fake_llm

    llm_registry.register("llm.text", _factory)

    class _Immediate:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def submit(self, fn):
            class F:
                def result(self, timeout=None):
                    return fn()

            return F()

    monkeypatch.setattr(
        "graph.intent_node.ThreadPoolExecutor",
        lambda *a, **k: _Immediate(),
    )
    monkeypatch.setattr(
        "my_llm.invoke_llm_resilient",
        lambda llm, messages: MagicMock(
            content='{"intent":"chitchat","confidence":0.95,"slots":{}}'
        ),
    )

    clf = LlmIntentClassifier()
    result = clf.classify({"input_text": "你好", "input_image": None})
    assert result.intent == "chitchat"
    assert seen.get("llm") is fake_llm
    reset_all_for_tests()
