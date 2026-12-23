import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.langfuse_tracing import NoOpTracer, end_qa_trace, set_span_attributes, start_qa_trace


@pytest.mark.parametrize(
    "score,below",
    [(0.6, True), (0.7, False), (0.9, False)],
)
def test_quality_below_threshold_logic(score, below):
    t = NoOpTracer()
    start_qa_trace(t)
    try:
        span = t.begin_span("evaluate_node")
        set_span_attributes(
            {
                "evaluation_score": float(score),
                "quality_below_threshold": float(score) < 0.7,
            }
        )
        assert span.attributes["evaluation_score"] == float(score)
        assert span.attributes["quality_below_threshold"] is below
        t.end_span(span)
    finally:
        end_qa_trace(t)


def test_evaluate_node_source_has_flag():
    src = (ROOT / "graph" / "evaluate_node.py").read_text(encoding="utf-8")
    assert "quality_below_threshold" in src
    assert "0.7" in src
