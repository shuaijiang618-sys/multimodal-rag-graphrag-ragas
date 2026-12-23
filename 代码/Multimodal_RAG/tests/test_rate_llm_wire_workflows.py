import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_workflows_use_invoke_llm_resilient():
    # Chatbot LLM calls live in authoritative qa_graph after unify.
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "invoke_llm_resilient" in src
    assert src.count("invoke_llm_resilient") >= 4
    for name in ("workflow.py", "workflow_gradio.py"):
        assert "get_qa_graph" in (ROOT / "graph" / name).read_text(encoding="utf-8")
