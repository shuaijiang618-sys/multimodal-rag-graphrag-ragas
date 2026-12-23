import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_execute_graph_uses_run_qa_guarded_async():
    src = (ROOT / "graph" / "workflow.py").read_text(encoding="utf-8")
    assert "run_qa_guarded_async" in src
    assert "get_qa_graph" in src
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
