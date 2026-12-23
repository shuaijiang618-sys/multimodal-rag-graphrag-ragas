import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_KEYS = (
    "MW_TENANT_REQUIRED",
    "MW_CACHE_ENABLED",
    "MW_CACHE_TTL_SECONDS",
    "MW_AUDIT_ENABLED",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_mw_defaults():
    s = get_settings()
    assert s.mw_tenant_required is True
    assert s.mw_cache_enabled is True
    assert s.mw_cache_ttl_seconds == 60
    assert s.mw_audit_enabled is True


def test_mw_overrides(monkeypatch):
    monkeypatch.setenv("MW_TENANT_REQUIRED", "false")
    monkeypatch.setenv("MW_CACHE_ENABLED", "0")
    monkeypatch.setenv("MW_CACHE_TTL_SECONDS", "30")
    monkeypatch.setenv("MW_AUDIT_ENABLED", "off")
    clear_settings_cache()
    s = get_settings()
    assert s.mw_tenant_required is False
    assert s.mw_cache_enabled is False
    assert s.mw_cache_ttl_seconds == 30
    assert s.mw_audit_enabled is False


def test_mw_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("MW_TENANT_REQUIRED", "maybe")
    monkeypatch.setenv("MW_CACHE_TTL_SECONDS", "0")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.mw_tenant_required is True
    assert s.mw_cache_ttl_seconds == 60
    assert any("[mw-config]" in r.message for r in caplog.records)
