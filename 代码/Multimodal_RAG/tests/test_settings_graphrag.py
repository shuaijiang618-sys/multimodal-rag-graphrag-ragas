import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("GRAPHRAG_ENABLED", raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_graphrag_default_false():
    s = get_settings()
    assert s.graphrag_enabled is False


def test_graphrag_overrides(monkeypatch):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "true")
    clear_settings_cache()
    assert get_settings().graphrag_enabled is True
    monkeypatch.setenv("GRAPHRAG_ENABLED", "1")
    clear_settings_cache()
    assert get_settings().graphrag_enabled is True
    monkeypatch.setenv("GRAPHRAG_ENABLED", "false")
    clear_settings_cache()
    assert get_settings().graphrag_enabled is False


def test_graphrag_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "maybe")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.graphrag_enabled is False
    assert any("[graph-config]" in r.message for r in caplog.records)
