import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_my_search_uses_run_tool():
    src = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "run_tool" in src
    assert "from utils.tool_sandbox import run_tool" in src
    # direct client call only inside body used by run_tool
    assert "get_zhipu_client().web_search" in src
    assert "user_name" in src
