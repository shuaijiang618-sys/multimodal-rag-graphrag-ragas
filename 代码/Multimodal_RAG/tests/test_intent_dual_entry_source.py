import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIRED = (
    "intent_node",
    "route_by_intent",
    "chitchat_node",
    "clarify_node",
    "refuse_node",
    "web_disabled_node",
)


def _read(name: str) -> str:
    return (ROOT / "graph" / name).read_text(encoding="utf-8")


def test_both_workflows_have_intent_symbols():
    # Topology lives in authoritative qa_graph after Registry unify.
    text = _read("qa_graph.py")
    for sym in REQUIRED:
        assert sym in text, f"qa_graph.py missing {sym}"
    for fname in ("workflow.py", "workflow_gradio.py"):
        assert "get_qa_graph" in _read(fname)


def test_no_process_input_route_only_image_main_edge():
    needle = "add_conditional_edges('process_input', route_only_image"
    for fname in ("qa_graph.py", "workflow.py", "workflow_gradio.py"):
        text = _read(fname)
        assert needle not in text, f"{fname} still uses route_only_image after process_input"


def test_interrupt_before_human_approval_retained():
    text = _read("qa_graph.py")
    assert "interrupt_before" in text
    assert "human_approval" in text
