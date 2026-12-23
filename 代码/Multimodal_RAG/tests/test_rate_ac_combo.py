import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.admission_control import OVERLOAD_USER_MESSAGE, reset_for_tests
from utils.qa_entry import DEP_UNAVAILABLE_USER_MESSAGE, run_qa_guarded
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError
from utils.settings import clear_settings_cache, get_settings


def test_overload_message_has_no_secrets():
    assert "api" not in OVERLOAD_USER_MESSAGE.lower() or "api_key" not in OVERLOAD_USER_MESSAGE.lower()
    assert "password" not in OVERLOAD_USER_MESSAGE.lower()
    assert "sk-" not in OVERLOAD_USER_MESSAGE


def test_dep_message_safe():
    assert "api_key" not in DEP_UNAVAILABLE_USER_MESSAGE.lower()
    assert "password" not in DEP_UNAVAILABLE_USER_MESSAGE.lower()


def test_dep_exhausted_user_facing():
    clear_settings_cache()
    reset_for_tests(global_concurrency=4, user_max=10, window_seconds=60)

    def boom():
        raise DependencyExhaustedError("llm", DependencyTimeoutError("llm", 1))

    out = run_qa_guarded("u", boom)
    assert out == DEP_UNAVAILABLE_USER_MESSAGE
    assert "Traceback" not in out


def test_illegal_config_fallback(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_GLOBAL_CONCURRENCY", "-1")
    monkeypatch.setenv("DEP_MAX_RETRIES", "nope")
    clear_settings_cache()
    s = get_settings()
    assert s.rate_limit_global_concurrency == 8
    assert s.dep_max_retries == 2
