import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import admission_control as ac
from utils import qa_audit as audit
from utils import qa_cache as cache
from utils.qa_entry import run_qa_guarded
from utils.settings import clear_settings_cache
from utils.tenant_context import MSG_TENANT_REJECTED


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    for k in (
        "MW_TENANT_REQUIRED",
        "MW_CACHE_ENABLED",
        "MW_CACHE_TTL_SECONDS",
        "MW_AUDIT_ENABLED",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    ac.reset_for_tests(global_concurrency=8, user_max=100, window_seconds=60)
    cache.reset_for_tests(ttl_seconds=60)
    audit.reset_for_tests()
    yield
    clear_settings_cache()
    cache.reset_for_tests()
    audit.reset_for_tests()


def test_missing_tenant_rejected():
    out = run_qa_guarded("u", lambda: "should-not", tenant_id=None, query="q")
    assert out == MSG_TENANT_REJECTED
    actions = [e["action"] for e in audit.list_events()]
    assert "qa_end" in actions


def test_cache_hit_and_audit():
    run_qa_guarded("u", lambda: "answer-1", tenant_id="t1", query="hello")
    audit.reset_for_tests()
    out = run_qa_guarded("u", lambda: "answer-2", tenant_id="t1", query="hello")
    assert out == "answer-1"
    actions = [e["action"] for e in audit.list_events()]
    assert "cache_hit" in actions


def test_rate_limited_not_cached(monkeypatch):
    ac.reset_for_tests(global_concurrency=1, user_max=1, window_seconds=60)
    assert run_qa_guarded("u", lambda: "ok", tenant_id="t", query="q1") == "ok"
    out = run_qa_guarded("u", lambda: "ok2", tenant_id="t", query="q2")
    assert "繁忙" in out
