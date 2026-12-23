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


def test_retriever_attrs():
    rec = MemoryRecorder()
    t = LangfuseTracer(recorder=rec)

    @wrap_node("retriever_node")
    def fake_retriever():
        docs = [{"text": "a" * 210}, {"text": "b"}]
        set_span_attributes({
            "hit_count": len(docs),
            "hit_preview": [str(d.get("text") or "") for d in docs],
        })
        return docs

    with qa_trace_scope(t, configurable={"user_name": "U", "thread_id": "S"}):
        fake_retriever()
    attrs = rec.traces[0].spans[0].attributes
    assert attrs["hit_count"] == 2
    assert attrs["hit_preview"][0].endswith("…")


def test_search_node_source_wires_attrs():
    text = (ROOT / "graph" / "search_node.py").read_text(encoding="utf-8")
    assert "set_span_attributes" in text
    assert "hit_preview" in text
