import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_dual_entry_and_human_interrupt():
    cli = (ROOT / "graph" / "workflow.py").read_text(encoding="utf-8")
    gr = (ROOT / "graph" / "workflow_gradio.py").read_text(encoding="utf-8")
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "run_qa_guarded_async" in cli
    assert "admit_or_reject" in gr
    assert "interrupt_before" in qa
