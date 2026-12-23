import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import clear_settings_cache, get_settings

_KEYS = (
    "INGEST_MAX_RUNNING",
    "INGEST_QUEUE_MAX",
    "INGEST_JOB_TIMEOUT_MS",
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_ingest_defaults():
    s = get_settings()
    assert s.ingest_max_running == 2
    assert s.ingest_queue_max == 8
    assert s.ingest_job_timeout_ms == 600000


def test_ingest_overrides(monkeypatch):
    monkeypatch.setenv("INGEST_MAX_RUNNING", "3")
    monkeypatch.setenv("INGEST_QUEUE_MAX", "0")
    monkeypatch.setenv("INGEST_JOB_TIMEOUT_MS", "1000")
    clear_settings_cache()
    s = get_settings()
    assert s.ingest_max_running == 3
    assert s.ingest_queue_max == 0
    assert s.ingest_job_timeout_ms == 1000


def test_ingest_illegal_fallback(monkeypatch, caplog):
    monkeypatch.setenv("INGEST_MAX_RUNNING", "0")
    monkeypatch.setenv("INGEST_QUEUE_MAX", "-1")
    monkeypatch.setenv("INGEST_JOB_TIMEOUT_MS", "abc")
    clear_settings_cache()
    with caplog.at_level("WARNING"):
        s = get_settings()
    assert s.ingest_max_running == 2
    assert s.ingest_queue_max == 8
    assert s.ingest_job_timeout_ms == 600000
    assert any("[ingest-config]" in r.message for r in caplog.records)
