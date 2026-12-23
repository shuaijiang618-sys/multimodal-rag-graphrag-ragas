import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.filter_safety import build_user_eq_filter
from utils.tenant_context import (
    MSG_TENANT_REJECTED,
    TenantRejectedError,
    get_tenant_id,
    reset_request_context,
    scoped_user_id,
    set_request_context,
    validate_tenant_id,
)


def test_validate_tenant_ok():
    assert validate_tenant_id("acme") == "acme"


def test_validate_tenant_empty():
    with pytest.raises(TenantRejectedError) as ei:
        validate_tenant_id("")
    assert ei.value.user_message == MSG_TENANT_REJECTED


def test_scoped_user_no_cross_literal():
    a = scoped_user_id("tenantA", "u1")
    b = scoped_user_id("tenantB", "u1")
    assert "tenantA" in a and "tenantB" not in a
    assert "tenantB" in b and "tenantA" not in b
    fa = build_user_eq_filter(a)
    fb = build_user_eq_filter(b)
    assert "tenantA" in fa and "tenantB" not in fa
    assert "tenantB" in fb and "tenantA" not in fb


def test_contextvars_roundtrip():
    tokens = set_request_context("t1", "rid")
    assert get_tenant_id() == "t1"
    reset_request_context(tokens)
    assert get_tenant_id() is None
