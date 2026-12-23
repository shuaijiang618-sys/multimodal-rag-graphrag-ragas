import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_dual_entry_uses_factory_not_handwritten_memory():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "get_checkpointer" in qa
    assert "InMemorySaver(" not in qa
    assert "interrupt_before" in qa
    assert "human_approval" in qa
    for name in ("workflow.py", "workflow_gradio.py"):
        text = (ROOT / "graph" / name).read_text(encoding="utf-8")
        assert "ensure_session_id" in text
        assert "resume_lock" in text
        assert "InMemorySaver(" not in text
        assert "get_qa_graph" in text
