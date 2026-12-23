import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.egress_policy import EGRESS_DENY_USER_MESSAGE
from utils.settings import clear_settings_cache
from utils.tool_sandbox import reset_for_tests


def test_empty_allowlist_denies(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "")
    clear_settings_cache()
    sb = reset_for_tests()
    out = sb.run_tool("u", "my_search", lambda: "ok", egress_host="open.bigmodel.cn")
    assert out == EGRESS_DENY_USER_MESSAGE


def test_allowlist_and_host_match_ok(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "open.bigmodel.cn")
    clear_settings_cache()
    sb = reset_for_tests(quota_max=5, concurrency=2, timeout_ms=1000)
    assert sb.run_tool("u", "my_search", lambda: "ok", egress_host="open.bigmodel.cn") == "ok"


def test_interrupt_and_jail_still_present():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
    assert "human_approval" in qa
    for name in ("workflow.py", "workflow_gradio.py"):
        assert "get_qa_graph" in (ROOT / "graph" / name).read_text(encoding="utf-8")
    jail = (ROOT / "utils" / "path_jail.py").read_text(encoding="utf-8")
    assert "assert_readable_path" in jail or "allowed" in jail.lower()
