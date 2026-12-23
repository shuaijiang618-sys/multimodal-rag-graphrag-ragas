import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.admission_control import (
    OVERLOAD_USER_MESSAGE,
    RateLimitedError,
    reset_for_tests,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "RATE_LIMIT_GLOBAL_CONCURRENCY",
        "RATE_LIMIT_USER_MAX",
        "RATE_LIMIT_USER_WINDOW_SECONDS",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_global_concurrency_full_rejects():
    c = reset_for_tests(global_concurrency=1, user_max=100, window_seconds=60)
    t1 = c.try_enter("u1")
    with pytest.raises(RateLimitedError) as ei:
        c.try_enter("u2")
    assert ei.value.reason == "global_concurrency"
    assert ei.value.user_message == OVERLOAD_USER_MESSAGE
    t1.release()
    t2 = c.try_enter("u2")
    t2.release()


def test_user_rate_r_plus_one():
    c = reset_for_tests(global_concurrency=10, user_max=2, window_seconds=60)
    t1 = c.try_enter("alice")
    t1.release()
    t2 = c.try_enter("alice")
    t2.release()
    with pytest.raises(RateLimitedError) as ei:
        c.try_enter("alice")
    assert ei.value.reason == "user_rate"


def test_users_isolated():
    c = reset_for_tests(global_concurrency=10, user_max=1, window_seconds=60)
    t_a = c.try_enter("A")
    t_a.release()
    with pytest.raises(RateLimitedError):
        c.try_enter("A")
    t_b = c.try_enter("B")
    t_b.release()


def test_fail_closed_on_controller_fault(monkeypatch):
    c = reset_for_tests(global_concurrency=2, user_max=10, window_seconds=60)

    def boom(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(c, "_normalize_user", boom)
    with pytest.raises(RateLimitedError) as ei:
        c.try_enter("x")
    assert ei.value.reason == "controller_fault"


def test_no_queue_api():
    import utils.admission_control as mod

    src = Path(mod.__file__).read_text(encoding="utf-8")
    assert "queue.Queue" not in src
    assert "BoundedSemaphore" in src
