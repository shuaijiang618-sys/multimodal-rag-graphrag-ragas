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


def test_search_context_attrs_truncation_and_count():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("search_context")
    def fake_search():
        pieces = ["short", "z" * 250]
        set_span_attributes({"hit_count": len(pieces), "hit_preview": pieces})
        return "ok"

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        fake_search()
    attrs = rec.traces[0].spans[0].attributes
    assert attrs["hit_count"] == 2
    assert attrs["hit_preview"][0] == "short"
    assert attrs["hit_preview"][1].endswith("…")


def test_tools_source_wires_set_span_attributes():
    text = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "set_span_attributes" in text
    assert "hit_count" in text
    assert "hit_preview" in text
