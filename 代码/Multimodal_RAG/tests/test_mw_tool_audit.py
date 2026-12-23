import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import qa_audit as audit
from utils import tool_sandbox as ts
from utils.settings import clear_settings_cache
from utils.tenant_context import set_request_context, reset_request_context


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "example.com")
    clear_settings_cache()
    audit.reset_for_tests()
    ts.reset_for_tests()
    yield
    clear_settings_cache()
    audit.reset_for_tests()


def test_run_tool_emits_tool_result():
    tokens = set_request_context("t1", "r1")
    try:
        out = ts.get_tool_sandbox().run_tool(
            "u",
            "web",
            lambda: "hello",
            egress_host="example.com",
        )
        assert "hello" in out
    finally:
        reset_request_context(tokens)
    actions = [e["action"] for e in audit.list_events()]
    assert "tool_result" in actions
