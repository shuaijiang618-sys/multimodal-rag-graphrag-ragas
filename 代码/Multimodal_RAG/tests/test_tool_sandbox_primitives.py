import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache
from utils.tool_sandbox import (
    TRUNCATION_MARK,
    ToolConcurrencyExceeded,
    ToolQuotaExceeded,
    ToolSandbox,
    reset_for_tests,
    truncate_output,
)


@pytest.fixture(autouse=True)
def _clean():
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_truncate_over_limit():
    big = "a" * 1000
    out = truncate_output(big, 100)
    assert len(out.encode("utf-8")) <= 100
    assert TRUNCATION_MARK in out


def test_truncate_exact_ok():
    s = "hello"
    assert truncate_output(s, len(s.encode("utf-8"))) == s


def test_quota_r_plus_one():
    sb = reset_for_tests(quota_max=2, window_seconds=60, concurrency=10)
    sb._check_quota("u")
    sb._check_quota("u")
    with pytest.raises(ToolQuotaExceeded):
        sb._check_quota("u")


def test_quota_users_isolated():
    sb = reset_for_tests(quota_max=1, window_seconds=60, concurrency=10)
    sb._check_quota("A")
    with pytest.raises(ToolQuotaExceeded):
        sb._check_quota("A")
    sb._check_quota("B")


def test_concurrency_k_plus_one():
    sb = reset_for_tests(quota_max=100, window_seconds=60, concurrency=1)
    sb._try_acquire()
    with pytest.raises(ToolConcurrencyExceeded):
        sb._try_acquire()
    sb._release()
