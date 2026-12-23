import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import ConfigInvalidError, clear_settings_cache, get_settings


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "CHECKPOINT_BACKEND",
        "CHECKPOINT_POSTGRES_URI",
        "CHECKPOINT_TTL_SECONDS",
        "CHECKPOINT_CONNECT_TIMEOUT_MS",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_defaults_memory():
    clear_settings_cache()
    s = get_settings()
    assert s.checkpoint_backend == "memory"
    assert s.checkpoint_postgres_uri is None
    assert s.checkpoint_ttl_seconds == 604800
    assert s.checkpoint_connect_timeout_ms == 3000


def test_backend_postgres(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "Postgres")
    clear_settings_cache()
    assert get_settings().checkpoint_backend == "postgres"


def test_illegal_backend_hard_fail(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "redis")
    clear_settings_cache()
    with pytest.raises((ConfigInvalidError, ValidationError)):
        get_settings()


def test_ttl_illegal_fallback(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_TTL_SECONDS", "abc")
    clear_settings_cache()
    assert get_settings().checkpoint_ttl_seconds == 604800


def test_ttl_non_positive_fallback(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_TTL_SECONDS", "0")
    clear_settings_cache()
    assert get_settings().checkpoint_ttl_seconds == 604800


def test_timeout_fallback(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_CONNECT_TIMEOUT_MS", "-1")
    clear_settings_cache()
    assert get_settings().checkpoint_connect_timeout_ms == 3000


def test_empty_uri_none(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_POSTGRES_URI", "  ")
    clear_settings_cache()
    assert get_settings().checkpoint_postgres_uri is None
