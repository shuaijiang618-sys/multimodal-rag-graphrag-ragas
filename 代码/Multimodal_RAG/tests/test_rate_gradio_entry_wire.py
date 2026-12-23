import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_submit_llm_uses_admit_or_reject():
    src = (ROOT / "graph" / "workflow_gradio.py").read_text(encoding="utf-8")
    assert "admit_or_reject" in src
    assert "get_qa_graph" in src
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
