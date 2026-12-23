import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from my_llm import invoke_llm_resilient
from utils.langfuse_tracing import (
    MemoryRecorder,
    NoOpTracer,
    end_qa_trace,
    start_qa_trace,
)
from utils.settings import clear_settings_cache


def test_invoke_writes_tokens(monkeypatch):
    monkeypatch.setenv("DEP_TIMEOUT_LLM_MS", "5000")
    monkeypatch.setenv("DEP_MAX_RETRIES", "0")
    clear_settings_cache()
    rec = MemoryRecorder()
    t = NoOpTracer(recorder=rec)
    start_qa_trace(t)
    try:
        span = t.begin_span("third_chatbot")
        llm = MagicMock()
        llm.invoke.return_value = SimpleNamespace(
            content="ok",
            response_metadata={
                "token_usage": {"prompt_tokens": 11, "completion_tokens": 22}
            },
        )
        out = invoke_llm_resilient(llm, ["hi"])
        assert out.content == "ok"
        assert span.attributes.get("tokens_in") == 11
        assert span.attributes.get("tokens_out") == 22
        t.end_span(span)
    finally:
        end_qa_trace(t)
        clear_settings_cache()


def test_invoke_no_usage_ok(monkeypatch):
    monkeypatch.setenv("DEP_TIMEOUT_LLM_MS", "5000")
    monkeypatch.setenv("DEP_MAX_RETRIES", "0")
    clear_settings_cache()
    t = NoOpTracer()
    start_qa_trace(t)
    try:
        span = t.begin_span("third_chatbot")
        llm = MagicMock()
        llm.invoke.return_value = SimpleNamespace(content="ok", response_metadata={})
        out = invoke_llm_resilient(llm, ["hi"])
        assert out.content == "ok"
        assert "tokens_in" not in span.attributes
        t.end_span(span)
    finally:
        end_qa_trace(t)
        clear_settings_cache()


def test_invoke_no_span_ok(monkeypatch):
    monkeypatch.setenv("DEP_TIMEOUT_LLM_MS", "5000")
    monkeypatch.setenv("DEP_MAX_RETRIES", "0")
    clear_settings_cache()
    llm = MagicMock()
    llm.invoke.return_value = SimpleNamespace(
        content="ok",
        response_metadata={
            "token_usage": {"prompt_tokens": 1, "completion_tokens": 2}
        },
    )
    assert invoke_llm_resilient(llm, ["hi"]).content == "ok"
    clear_settings_cache()
