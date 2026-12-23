import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings


import pytest


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("INTENT_CONFIDENCE_THRESHOLD", "INTENT_TIMEOUT_MS"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_intent_defaults():
    clear_settings_cache()
    s = get_settings()
    assert s.intent_confidence_threshold == 0.65
    assert s.intent_timeout_ms == 5000


def test_intent_threshold_override(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.8")
    clear_settings_cache()
    assert get_settings().intent_confidence_threshold == 0.8


def test_intent_timeout_override(monkeypatch):
    monkeypatch.setenv("INTENT_TIMEOUT_MS", "8000")
    clear_settings_cache()
    assert get_settings().intent_timeout_ms == 8000


def test_intent_threshold_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "abc")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        assert get_settings().intent_confidence_threshold == 0.65
    assert any("[intent-config]" in r.message for r in caplog.records)


def test_intent_threshold_oob_fallback(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "1.5")
    clear_settings_cache()
    assert get_settings().intent_confidence_threshold == 0.65


def test_intent_timeout_non_positive_fallback(monkeypatch):
    monkeypatch.setenv("INTENT_TIMEOUT_MS", "0")
    clear_settings_cache()
    assert get_settings().intent_timeout_ms == 5000
