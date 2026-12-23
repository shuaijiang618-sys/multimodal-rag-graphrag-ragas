import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "ENABLE_LANGFUSE",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_HOST",
        "LANGFUSE_TIMEOUT_MS",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_defaults_off():
    clear_settings_cache()
    s = get_settings()
    assert s.enable_langfuse is False
    assert s.langfuse_host == "https://cloud.langfuse.com"
    assert s.langfuse_timeout_ms == 2000
    assert s.langfuse_public_key is None


def test_enable_true(monkeypatch):
    monkeypatch.setenv("ENABLE_LANGFUSE", "yes")
    clear_settings_cache()
    assert get_settings().enable_langfuse is True


def test_illegal_bool_false(monkeypatch):
    monkeypatch.setenv("ENABLE_LANGFUSE", "maybe")
    clear_settings_cache()
    assert get_settings().enable_langfuse is False


def test_timeout_illegal_fallback(monkeypatch):
    monkeypatch.setenv("LANGFUSE_TIMEOUT_MS", "abc")
    clear_settings_cache()
    assert get_settings().langfuse_timeout_ms == 2000


def test_timeout_non_positive_fallback(monkeypatch):
    monkeypatch.setenv("LANGFUSE_TIMEOUT_MS", "0")
    clear_settings_cache()
    assert get_settings().langfuse_timeout_ms == 2000


def test_empty_keys_none(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "  ")
    clear_settings_cache()
    assert get_settings().langfuse_public_key is None
