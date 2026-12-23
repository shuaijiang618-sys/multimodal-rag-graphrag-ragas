import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.my_state import MultiModalRAGState


def test_intent_fields_assignable():
    state: MultiModalRAGState = {
        "messages": [],
        "input_type": "has_text",
        "context_retrieved": None,
        "images_retrieved": None,
        "evaluate_score": None,
        "final_response": None,
        "input_image": None,
        "input_text": "hello",
        "intent": "kb_qa",
        "intent_confidence": 0.9,
        "intent_slots": {"q": "flink"},
        "intent_routed": "kb_qa",
    }
    assert state["intent"] == "kb_qa"
    assert state["intent_confidence"] == 0.9
    assert state["intent_slots"]["q"] == "flink"
    assert state["intent_routed"] == "kb_qa"


def test_intent_fields_on_annotations():
    anns = MultiModalRAGState.__annotations__
    assert "intent" in anns
    assert "intent_confidence" in anns
    assert "intent_slots" in anns
    assert "intent_routed" in anns
