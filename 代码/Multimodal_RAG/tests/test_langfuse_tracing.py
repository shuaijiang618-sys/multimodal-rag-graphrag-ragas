import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.langfuse_tracing import (
    LangfuseTracer,
    MemoryRecorder,
    NoOpTracer,
    get_tracer,
    qa_trace_scope,
    resolve_user_id,
    safe_span_attributes,
    set_span_attributes,
    truncate_preview,
    wrap_node,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "ENABLE_LANGFUSE",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_HOST",
        "LANGFUSE_TIMEOUT_MS",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_s1_disabled_noop(monkeypatch):
    monkeypatch.setenv("ENABLE_LANGFUSE", "false")
    clear_settings_cache()
    rec = MemoryRecorder()
    t = get_tracer(recorder=rec)
    assert isinstance(t, NoOpTracer)
    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S1"}):
        pass
    assert len(rec.traces) == 0
    assert rec.external_creates == 0


def test_s2_missing_keys_degraded(monkeypatch, caplog):
    monkeypatch.setenv("ENABLE_LANGFUSE", "true")
    clear_settings_cache()
    rec = MemoryRecorder()
    with caplog.at_level(logging.WARNING):
        t = get_tracer(recorder=rec)
    assert isinstance(t, NoOpTracer)
    assert any("langfuse-degraded" in r.message for r in caplog.records)


def test_p1_redacts_keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    clear_settings_cache()
    attrs = safe_span_attributes({"note": "sk-secret-value", "ok": "hello"})
    assert attrs["note"] == "[REDACTED]"
    assert attrs["ok"] == "hello"
    assert "sk-secret-value" not in str(attrs)


def test_p3_user_id_priority():
    assert resolve_user_id("A", "B") == "A"
    assert resolve_user_id(None, "B") == "B"
    assert resolve_user_id(None, None) == "anonymous"
    assert resolve_user_id("  ", "B") == "B"


def test_truncate_200():
    assert truncate_preview("x" * 200) == "x" * 200
    assert truncate_preview("x" * 201).endswith("…")
    assert len(truncate_preview("x" * 201)) == 201  # 200 + ellipsis char


def test_t1_valid_tracer_creates_trace():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)
    with qa_trace_scope(t, configurable={"user_name": "ZS", "thread_id": "thr-1"}):
        assert len(rec.traces) == 1
        assert rec.traces[0].name == "qa_request"
        assert rec.traces[0].user_id == "ZS"
        assert rec.traces[0].session_id == "thr-1"


def test_wrap_node_records_span_and_error():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("process_input")
    def ok_node(x):
        return x + 1

    @wrap_node("first_chatbot")
    def bad_node():
        raise RuntimeError("api_key=sk-leak")

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        assert ok_node(1) == 2
        with pytest.raises(RuntimeError):
            bad_node()
    names = [s.name for s in rec.traces[0].spans]
    assert "process_input" in names
    err = [s for s in rec.traces[0].spans if s.name == "first_chatbot"][0]
    assert err.status == "error"
    assert err.error_summary
    assert "sk-leak" not in (err.error_summary or "")


def test_set_span_hit_preview_truncation():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("search_context")
    def search():
        set_span_attributes({"hit_count": 1, "hit_preview": ["y" * 250]})
        return "ok"

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        search()
    span = rec.traces[0].spans[0]
    assert span.attributes["hit_count"] == 1
    assert span.attributes["hit_preview"][0].endswith("…")
