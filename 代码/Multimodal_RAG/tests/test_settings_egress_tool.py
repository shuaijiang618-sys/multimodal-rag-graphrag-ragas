import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_KEYS = (
    "EGRESS_ALLOWLIST",
    "EGRESS_WEB_SEARCH_HOST",
    "TOOL_TIMEOUT_MS",
    "TOOL_QUOTA_USER_MAX",
    "TOOL_QUOTA_WINDOW_SECONDS",
    "TOOL_OUTPUT_MAX_BYTES",
    "TOOL_GLOBAL_CONCURRENCY",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_egress_tool_defaults():
    s = get_settings()
    assert s.egress_allowlist == ""
    assert s.egress_web_search_host == "open.bigmodel.cn"
    assert s.tool_timeout_ms == 15000
    assert s.tool_quota_user_max == 20
    assert s.tool_quota_window_seconds == 60
    assert s.tool_output_max_bytes == 65536
    assert s.tool_global_concurrency == 4


def test_egress_tool_overrides(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "open.bigmodel.cn,*.example.com")
    monkeypatch.setenv("EGRESS_WEB_SEARCH_HOST", "api.example.com")
    monkeypatch.setenv("TOOL_TIMEOUT_MS", "5000")
    monkeypatch.setenv("TOOL_QUOTA_USER_MAX", "5")
    clear_settings_cache()
    s = get_settings()
    assert "open.bigmodel.cn" in s.egress_allowlist
    assert s.egress_web_search_host == "api.example.com"
    assert s.tool_timeout_ms == 5000
    assert s.tool_quota_user_max == 5


def test_egress_tool_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("TOOL_TIMEOUT_MS", "0")
    monkeypatch.setenv("TOOL_GLOBAL_CONCURRENCY", "abc")
    monkeypatch.setenv("EGRESS_WEB_SEARCH_HOST", "")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.tool_timeout_ms == 15000
    assert s.tool_global_concurrency == 4
    assert s.egress_web_search_host == "open.bigmodel.cn"
    assert any("[egress-config]" in r.message for r in caplog.records)
