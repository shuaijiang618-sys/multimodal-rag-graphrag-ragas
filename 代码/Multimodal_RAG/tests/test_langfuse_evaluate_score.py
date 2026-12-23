import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.langfuse_tracing import (
    LangfuseTracer,
    MemoryRecorder,
    qa_trace_scope,
    set_span_attributes,
    wrap_node,
)


def test_evaluation_score_attribute():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("evaluate_node")
    def fake_eval():
        score_f = 0.85
        set_span_attributes({"evaluation_score": score_f})
        return {"evaluate_score": score_f}

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        out = fake_eval()
    assert out["evaluate_score"] == 0.85
    assert rec.traces[0].spans[0].attributes["evaluation_score"] == 0.85


def test_evaluate_node_source_wires_score():
    text = (ROOT / "graph" / "evaluate_node.py").read_text(encoding="utf-8")
    assert "evaluation_score" in text
    assert "set_span_attributes" in text
