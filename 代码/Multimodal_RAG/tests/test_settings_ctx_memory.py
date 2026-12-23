import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_CTX_KEYS = (
    "CTX_WINDOW_TURNS",
    "CTX_SUMMARY_MAX_CHARS",
    "CTX_SUMMARY_TIMEOUT_MS",
    "CTX_MEMORY_TTL_SECONDS",
    "CTX_MEMORY_MIN_SCORE",
    "CTX_MEMORY_WRITE_WITHOUT_SCORE",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _CTX_KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_ctx_defaults():
    s = get_settings()
    assert s.ctx_window_turns == 10
    assert s.ctx_summary_max_chars == 2000
    assert s.ctx_summary_timeout_ms == 8000
    assert s.ctx_memory_ttl_seconds == 2592000
    assert s.ctx_memory_min_score == 0.7
    assert s.ctx_memory_write_without_score is False


def test_ctx_overrides(monkeypatch):
    monkeypatch.setenv("CTX_WINDOW_TURNS", "6")
    monkeypatch.setenv("CTX_MEMORY_TTL_SECONDS", "86400")
    monkeypatch.setenv("CTX_MEMORY_MIN_SCORE", "0.8")
    monkeypatch.setenv("CTX_MEMORY_WRITE_WITHOUT_SCORE", "true")
    clear_settings_cache()
    s = get_settings()
    assert s.ctx_window_turns == 6
    assert s.ctx_memory_ttl_seconds == 86400
    assert s.ctx_memory_min_score == 0.8
    assert s.ctx_memory_write_without_score is True


def test_ctx_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("CTX_WINDOW_TURNS", "0")
    monkeypatch.setenv("CTX_MEMORY_MIN_SCORE", "1.5")
    monkeypatch.setenv("CTX_MEMORY_TTL_SECONDS", "abc")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.ctx_window_turns == 10
    assert s.ctx_memory_min_score == 0.7
    assert s.ctx_memory_ttl_seconds == 2592000
    assert any("[ctx-config]" in r.message for r in caplog.records)
