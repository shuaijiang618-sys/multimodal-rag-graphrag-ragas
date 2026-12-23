import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.egress_policy import EGRESS_DENY_USER_MESSAGE
from utils.settings import clear_settings_cache
from utils.tool_sandbox import (
    TOOL_CONCURRENCY_USER_MESSAGE,
    TOOL_QUOTA_USER_MESSAGE,
    TOOL_TIMEOUT_USER_MESSAGE,
    TRUNCATION_MARK,
    reset_for_tests,
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "ok.example.com")
    monkeypatch.setenv("DEP_RETRY_BACKOFF_MS", "1")
    monkeypatch.setenv("DEP_MAX_RETRIES", "0")
    monkeypatch.setenv("DEP_TIMEOUT_WEB_MS", "100")
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_run_tool_success():
    sb = reset_for_tests(timeout_ms=1000, concurrency=2, quota_max=10, output_max_bytes=1000)
    out = sb.run_tool("u", "t", lambda: "hello", egress_host="ok.example.com")
    assert out == "hello"


def test_run_tool_egress_deny(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "other.com")
    clear_settings_cache()
    sb = reset_for_tests()
    out = sb.run_tool("u", "t", lambda: "x", egress_host="ok.example.com")
    assert out == EGRESS_DENY_USER_MESSAGE


def test_run_tool_timeout():
    sb = reset_for_tests(timeout_ms=50, concurrency=2, quota_max=10)
    out = sb.run_tool("u", "t", lambda: time.sleep(0.5) or "x", egress_host="ok.example.com")
    assert out == TOOL_TIMEOUT_USER_MESSAGE


def test_run_tool_quota():
    sb = reset_for_tests(quota_max=1, concurrency=5, timeout_ms=1000)
    assert sb.run_tool("u", "t", lambda: "a", egress_host="ok.example.com") == "a"
    assert sb.run_tool("u", "t", lambda: "b", egress_host="ok.example.com") == TOOL_QUOTA_USER_MESSAGE


def test_run_tool_concurrency():
    sb = reset_for_tests(quota_max=20, concurrency=1, timeout_ms=2000)
    sb._try_acquire()
    out = sb.run_tool("u", "t", lambda: "x", egress_host="ok.example.com")
    assert out == TOOL_CONCURRENCY_USER_MESSAGE
    sb._release()


def test_run_tool_truncate():
    sb = reset_for_tests(quota_max=10, concurrency=2, timeout_ms=1000, output_max_bytes=80)
    out = sb.run_tool("u", "t", lambda: "z" * 500, egress_host="ok.example.com")
    assert TRUNCATION_MARK in out
    assert len(out.encode("utf-8")) <= 80
    assert "api_key" not in out.lower()
