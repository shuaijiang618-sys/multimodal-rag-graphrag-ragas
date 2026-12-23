import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.egress_policy import (
    EGRESS_DENY_USER_MESSAGE,
    EgressDeniedError,
    assert_egress_allowed,
    host_allowed,
    parse_allowlist,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("EGRESS_ALLOWLIST", raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_empty_deny_all():
    assert parse_allowlist("") == []
    assert host_allowed("open.bigmodel.cn", []) is False


def test_exact_and_suffix():
    rules = parse_allowlist("open.bigmodel.cn,*.example.com")
    assert host_allowed("open.bigmodel.cn", rules)
    assert host_allowed("example.com", rules)
    assert host_allowed("a.example.com", rules)
    assert not host_allowed("evil.com", rules)


def test_assert_deny(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "ok.com")
    clear_settings_cache()
    with pytest.raises(EgressDeniedError) as ei:
        assert_egress_allowed("bad.com")
    assert ei.value.user_message == EGRESS_DENY_USER_MESSAGE


def test_assert_allow(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "open.bigmodel.cn")
    clear_settings_cache()
    assert_egress_allowed("open.bigmodel.cn")


def test_fail_closed(monkeypatch):
    monkeypatch.setenv("EGRESS_ALLOWLIST", "ok.com")
    clear_settings_cache()
    import utils.egress_policy as mod

    monkeypatch.setattr(mod, "host_allowed", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(EgressDeniedError) as ei:
        assert_egress_allowed("ok.com")
    assert ei.value.reason == "policy_fault"


def test_invalid_rule_ignored(caplog):
    with caplog.at_level("WARNING"):
        rules = parse_allowlist("good.com,*.bad..,***")
    assert any(r.value == "good.com" for r in rules)
    assert any("[egress-config]" in r.message for r in caplog.records)
