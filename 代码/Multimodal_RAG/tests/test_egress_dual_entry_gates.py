import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.egress_policy import EGRESS_DENY_USER_MESSAGE
from utils.tool_sandbox import (
    TOOL_CONCURRENCY_USER_MESSAGE,
    TOOL_QUOTA_USER_MESSAGE,
    TOOL_TIMEOUT_USER_MESSAGE,
)


def test_workflows_share_my_search():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    reg = (ROOT / "utils" / "capability_registry.py").read_text(encoding="utf-8")
    tools = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "tool.web_search" in qa or "tool_registry" in qa
    assert "from graph.tools import my_search" in reg
    assert "run_tool" in tools
    for name in ("workflow.py", "workflow_gradio.py"):
        assert "get_qa_graph" in (ROOT / "graph" / name).read_text(encoding="utf-8")


def test_fixed_messages_no_secrets():
    for msg in (
        EGRESS_DENY_USER_MESSAGE,
        TOOL_QUOTA_USER_MESSAGE,
        TOOL_CONCURRENCY_USER_MESSAGE,
        TOOL_TIMEOUT_USER_MESSAGE,
    ):
        low = msg.lower()
        assert "api_key" not in low
        assert "password" not in low
        assert "sk-" not in low
