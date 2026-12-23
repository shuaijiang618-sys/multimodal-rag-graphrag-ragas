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
    for k in ("MW_TENANT_REQUIRED", "MW_CACHE_ENABLED", "MW_AUDIT_ENABLED"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    ac.reset_for_tests(global_concurrency=8, user_max=100, window_seconds=60)
    cache.reset_for_tests(ttl_seconds=60)
    audit.reset_for_tests()
    yield
    clear_settings_cache()


def test_combo_tenant_reject_and_cross_cache():
    assert (
        run_qa_guarded("u", lambda: "x", tenant_id=None, query="q")
        == MSG_TENANT_REJECTED
    )
    cache.reset_for_tests(ttl_seconds=60)
    run_qa_guarded("u", lambda: "secret-A", tenant_id="A", query="same")
    out = run_qa_guarded("u", lambda: "from-B", tenant_id="B", query="same")
    assert out == "from-B"
