import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import qa_audit as qa
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.delenv("MW_AUDIT_ENABLED", raising=False)
    clear_settings_cache()
    qa.reset_for_tests()
    yield
    clear_settings_cache()
    qa.reset_for_tests()


def test_emit_pair_and_list():
    qa.emit("qa_start", tenant_id="t", result="ok", request_id="r1")
    qa.emit("qa_end", tenant_id="t", result="ok", request_id="r1")
    ev = qa.list_events()
    assert len(ev) >= 2
    assert ev[0]["action"] == "qa_start"
    assert ev[1]["tenant_id"] == "t"


def test_redact_sk():
    qa.emit(
        "qa_end",
        tenant_id="t",
        result="ok",
        detail="key sk-abcdefghijklmnopqrst",
    )
    assert "sk-" not in str(qa.list_events()[-1]["detail"])


def test_fault_degraded():
    buf = qa.reset_for_tests(fault=True)
    buf.emit("qa_start", tenant_id="t", result="ok")
    actions = [e["action"] for e in buf.list_events()]
    assert "audit_degraded" in actions
