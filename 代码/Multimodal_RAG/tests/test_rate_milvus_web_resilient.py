import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_tools_and_search_node_use_resilient():
    tools = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    search = (ROOT / "graph" / "search_node.py").read_text(encoding="utf-8")
    # Milvus path still uses resilient_call directly
    assert "resilient_call" in tools
    assert 'dep_name="milvus"' in tools or "dep_name='milvus'" in tools
    # Web search goes through tool sandbox (which applies min(TOOL, DEP_WEB) + resilient_call)
    assert "run_tool" in tools
    assert "resilient_call" in search
