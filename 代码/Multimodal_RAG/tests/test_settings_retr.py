import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_KEYS = (
    "RETR_REWRITE_ENABLED",
    "RETR_RERANK_ENABLED",
    "RETR_TOP_K",
    "GOLDEN_SET_PATH",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_retr_defaults():
    s = get_settings()
    assert s.retr_rewrite_enabled is True
    assert s.retr_rerank_enabled is True
    assert s.retr_top_k == 5
    assert s.golden_set_path == "eval/golden_set.json"


def test_retr_overrides(monkeypatch):
    monkeypatch.setenv("RETR_REWRITE_ENABLED", "false")
    monkeypatch.setenv("RETR_RERANK_ENABLED", "0")
    monkeypatch.setenv("RETR_TOP_K", "10")
    monkeypatch.setenv("GOLDEN_SET_PATH", "eval/other.json")
    clear_settings_cache()
    s = get_settings()
    assert s.retr_rewrite_enabled is False
    assert s.retr_rerank_enabled is False
    assert s.retr_top_k == 10
    assert s.golden_set_path == "eval/other.json"


def test_retr_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("RETR_REWRITE_ENABLED", "maybe")
    monkeypatch.setenv("RETR_TOP_K", "0")
    monkeypatch.setenv("GOLDEN_SET_PATH", "")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.retr_rewrite_enabled is True
    assert s.retr_top_k == 5
    assert s.golden_set_path == "eval/golden_set.json"
    assert any("[retr-config]" in r.message for r in caplog.records)
