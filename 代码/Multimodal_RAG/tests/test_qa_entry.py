import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.admission_control import OVERLOAD_USER_MESSAGE, reset_for_tests
from utils.qa_entry import (
    DEP_UNAVAILABLE_USER_MESSAGE,
    admit_or_reject,
    run_qa_guarded,
    run_qa_guarded_async,
)
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean():
    clear_settings_cache()
    reset_for_tests(global_concurrency=2, user_max=10, window_seconds=60)
    yield
    clear_settings_cache()


def test_runner_success():
    assert run_qa_guarded("u", lambda: "ok") == "ok"


def test_rate_limit_skips_runner():
    held = reset_for_tests(global_concurrency=1, user_max=10, window_seconds=60)
    t = held.try_enter("holder")
    calls = {"n": 0}

    def runner():
        calls["n"] += 1
        return "nope"

    out = run_qa_guarded("other", runner)
    assert out == OVERLOAD_USER_MESSAGE
    assert calls["n"] == 0
    t.release()


def test_dep_exhausted_message():
    def runner():
        raise DependencyExhaustedError("llm", DependencyTimeoutError("llm", 1))

    assert run_qa_guarded("u", runner) == DEP_UNAVAILABLE_USER_MESSAGE


def test_finally_releases_slot():
    reset_for_tests(global_concurrency=1, user_max=10, window_seconds=60)
    assert run_qa_guarded("a", lambda: 1) == 1
    assert run_qa_guarded("b", lambda: 2) == 2


def test_async_guarded_success():
    import asyncio

    async def arun():
        return "async-ok"

    assert asyncio.run(run_qa_guarded_async("u", arun)) == "async-ok"


def test_admit_or_reject_overload():
    held = reset_for_tests(global_concurrency=1, user_max=10, window_seconds=60)
    t = held.try_enter("holder")
    msg = admit_or_reject("other")
    assert msg == OVERLOAD_USER_MESSAGE
    t.release()
