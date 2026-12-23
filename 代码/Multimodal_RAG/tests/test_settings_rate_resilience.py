import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_RATE_KEYS = (
    "RATE_LIMIT_GLOBAL_CONCURRENCY",
    "RATE_LIMIT_USER_MAX",
    "RATE_LIMIT_USER_WINDOW_SECONDS",
    "DEP_TIMEOUT_LLM_MS",
    "DEP_TIMEOUT_EMBED_MS",
    "DEP_TIMEOUT_MILVUS_MS",
    "DEP_TIMEOUT_WEB_MS",
    "DEP_MAX_RETRIES",
    "DEP_RETRY_BACKOFF_MS",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _RATE_KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_rate_defaults():
    s = get_settings()
    assert s.rate_limit_global_concurrency == 8
    assert s.rate_limit_user_max == 10
    assert s.rate_limit_user_window_seconds == 60
    assert s.dep_timeout_llm_ms == 60000
    assert s.dep_timeout_embed_ms == 30000
    assert s.dep_timeout_milvus_ms == 10000
    assert s.dep_timeout_web_ms == 15000
    assert s.dep_max_retries == 2
    assert s.dep_retry_backoff_ms == 200


def test_rate_overrides(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_GLOBAL_CONCURRENCY", "4")
    monkeypatch.setenv("RATE_LIMIT_USER_MAX", "3")
    monkeypatch.setenv("RATE_LIMIT_USER_WINDOW_SECONDS", "30")
    monkeypatch.setenv("DEP_TIMEOUT_LLM_MS", "1000")
    monkeypatch.setenv("DEP_MAX_RETRIES", "0")
    monkeypatch.setenv("DEP_RETRY_BACKOFF_MS", "50")
    clear_settings_cache()
    s = get_settings()
    assert s.rate_limit_global_concurrency == 4
    assert s.rate_limit_user_max == 3
    assert s.rate_limit_user_window_seconds == 30
    assert s.dep_timeout_llm_ms == 1000
    assert s.dep_max_retries == 0
    assert s.dep_retry_backoff_ms == 50


def test_rate_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("RATE_LIMIT_GLOBAL_CONCURRENCY", "0")
    monkeypatch.setenv("DEP_TIMEOUT_EMBED_MS", "abc")
    monkeypatch.setenv("DEP_MAX_RETRIES", "-1")
    monkeypatch.setenv("DEP_RETRY_BACKOFF_MS", "-5")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.rate_limit_global_concurrency == 8
    assert s.dep_timeout_embed_ms == 30000
    assert s.dep_max_retries == 2
    assert s.dep_retry_backoff_ms == 200
    assert any("[rate-config]" in r.message for r in caplog.records)
