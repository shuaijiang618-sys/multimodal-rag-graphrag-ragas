import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_intent_prepare_use_invoke_llm_resilient():
    intent = (ROOT / "graph" / "intent_node.py").read_text(encoding="utf-8")
    prep = (ROOT / "graph" / "prepare_context_node.py").read_text(encoding="utf-8")
    assert "invoke_llm_resilient" in intent
    assert "invoke_llm_resilient" in prep
