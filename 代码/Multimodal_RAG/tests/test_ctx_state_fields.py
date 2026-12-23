import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.my_state import MultiModalRAGState


def test_ctx_fields_assignable():
    state: MultiModalRAGState = {
        "messages": [],
        "input_type": "has_text",
        "context_retrieved": None,
        "images_retrieved": None,
        "evaluate_score": None,
        "final_response": None,
        "input_image": None,
        "input_text": "hi",
        "session_summary": "摘要",
        "ctx_budget_applied": True,
        "skip_long_term_memory": True,
    }
    assert state["session_summary"] == "摘要"
    assert state["ctx_budget_applied"] is True
    assert state["skip_long_term_memory"] is True


def test_ctx_fields_annotations():
    anns = MultiModalRAGState.__annotations__
    assert "session_summary" in anns
    assert "ctx_budget_applied" in anns
    assert "skip_long_term_memory" in anns
