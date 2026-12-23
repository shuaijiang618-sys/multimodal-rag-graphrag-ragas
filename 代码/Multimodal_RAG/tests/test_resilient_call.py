import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.resilient_call import (
    DependencyExhaustedError,
    DependencyTimeoutError,
    resilient_call,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("DEP_RETRY_BACKOFF_MS", raising=False)
    monkeypatch.setenv("DEP_RETRY_BACKOFF_MS", "1")
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_timeout_raises():
    def slow():
        time.sleep(0.5)
        return "ok"

    # N=0：超时属可重试，立即耗尽 → DependencyExhaustedError（cause=timeout）
    with pytest.raises(DependencyExhaustedError) as ei:
        resilient_call(slow, timeout_ms=50, max_retries=0, dep_name="slow")
    assert isinstance(ei.value.cause, DependencyTimeoutError)


def test_429_retries_bounded():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        raise RuntimeError("HTTP 429 too many requests")

    with pytest.raises(DependencyExhaustedError):
        resilient_call(flaky, timeout_ms=1000, max_retries=2, dep_name="x", backoff_ms=1)
    assert calls["n"] == 3  # 1 + 2


def test_401_no_blind_retry():
    calls = {"n": 0}

    def auth_fail():
        calls["n"] += 1
        raise RuntimeError("401 unauthorized")

    with pytest.raises(RuntimeError):
        resilient_call(auth_fail, timeout_ms=1000, max_retries=2, dep_name="x", backoff_ms=1)
    assert calls["n"] == 1


def test_success_no_retry():
    calls = {"n": 0}

    def ok():
        calls["n"] += 1
        return 42

    assert resilient_call(ok, timeout_ms=1000, max_retries=2, dep_name="x") == 42
    assert calls["n"] == 1


def test_timeout_then_exhausted():
    def slow():
        time.sleep(0.2)
        return 1

    with pytest.raises(DependencyExhaustedError) as ei:
        resilient_call(slow, timeout_ms=50, max_retries=1, dep_name="t", backoff_ms=1)
    assert isinstance(ei.value.cause, DependencyTimeoutError)
