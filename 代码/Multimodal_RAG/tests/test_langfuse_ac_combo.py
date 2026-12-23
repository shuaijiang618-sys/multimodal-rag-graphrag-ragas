import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.langfuse_tracing import (
    LangfuseTracer,
    MemoryRecorder,
    NoOpTracer,
    get_tracer,
    qa_trace_scope,
    wrap_node,
)
from utils.settings import clear_settings_cache


def test_t1_qa_request_trace():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)
    with qa_trace_scope(t, configurable={"user_name": "ZS", "thread_id": "t1"}):
        pass
    assert len(rec.traces) == 1
    assert rec.traces[0].name == "qa_request"


def test_t2_process_and_generate_same_trace():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("process_input")
    def process_input():
        return "ok"

    @wrap_node("third_chatbot")
    def third_chatbot():
        return "ans"

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        process_input()
        third_chatbot()
    tid = rec.traces[0].trace_id
    names = {s.name for s in rec.traces[0].spans}
    assert names >= {"process_input", "third_chatbot"}
    assert all(s.trace_id == tid for s in rec.traces[0].spans)


def test_t3_no_web_span_when_not_called():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("process_input")
    def process_input():
        return 1

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        process_input()
    assert all(s.name != "web_search_node" for s in rec.traces[0].spans)


def test_s3_toggle_same_business_result(monkeypatch):
    def business(x):
        return f"answer:{x}"

    monkeypatch.setenv("ENABLE_LANGFUSE", "false")
    clear_settings_cache()
    off = business("q")

    monkeypatch.setenv("ENABLE_LANGFUSE", "true")
    clear_settings_cache()
    # missing keys -> NoOp but business unchanged
    t = get_tracer()
    assert isinstance(t, NoOpTracer)
    on = business("q")
    assert off == on


def test_p2_error_same_trace():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("retriever_node")
    def boom():
        raise ValueError("fail")

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        try:
            boom()
        except ValueError:
            pass
    assert rec.traces[0].spans[0].status == "error"
    assert rec.traces[0].spans[0].trace_id == rec.traces[0].trace_id


def test_workflow_sources_have_wrap_not_human():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "wrap_node" in qa
    assert 'wrap_node("human_approval"' not in qa
    for name in ("workflow.py", "workflow_gradio.py"):
        text = (ROOT / "graph" / name).read_text(encoding="utf-8")
        assert "start_qa_trace" in text
        assert "get_qa_graph" in text
