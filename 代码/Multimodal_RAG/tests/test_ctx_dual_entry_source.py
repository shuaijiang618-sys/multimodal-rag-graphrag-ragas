import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_both_have_prepare_and_write_long_term():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "prepare_context" in qa
    assert "interrupt_before" in qa
    assert "human_approval" in qa
    for name in ("workflow.py", "workflow_gradio.py"):
        text = (ROOT / "graph" / name).read_text(encoding="utf-8")
        assert "write_long_term" in text
        assert "get_qa_graph" in text


def test_no_business_async_insert_call():
    for name in ("workflow.py", "workflow_gradio.py", "qa_graph.py"):
        text = (ROOT / "graph" / name).read_text(encoding="utf-8")
        live = [
            ln
            for ln in text.splitlines()
            if "async_insert" in ln and not ln.strip().startswith("#")
        ]
        assert live == [], f"{name} still calls async_insert: {live}"
