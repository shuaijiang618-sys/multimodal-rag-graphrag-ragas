"""Tenant validation, scoped user keys, request contextvars (Plan D5/D6/D19/D21)."""

from __future__ import annotations

import contextvars
import re

_TENANT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
MSG_TENANT_REJECTED = "缺少租户标识，无法处理请求。"

_tenant_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mw_tenant_id", default=None
)
_request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mw_request_id", default=None
)


class TenantRejectedError(Exception):
    def __init__(self, user_message: str = MSG_TENANT_REJECTED):
        self.user_message = user_message
        super().__init__(user_message)


def validate_tenant_id(tenant_id: str | None) -> str:
    if tenant_id is None:
        raise TenantRejectedError(MSG_TENANT_REJECTED)
    cleaned = str(tenant_id).strip()
    if not cleaned:
        raise TenantRejectedError(MSG_TENANT_REJECTED)
    if len(cleaned) > 64 or not _TENANT_RE.fullmatch(cleaned):
        raise TenantRejectedError(MSG_TENANT_REJECTED)
    return cleaned


def scoped_user_id(tenant_id: str, user_id: str) -> str:
    """Plan D6: must pass validate_user_id (charset + len≤64)."""
    t = validate_tenant_id(tenant_id)
    u = str(user_id or "").strip() or "anonymous"
    u = re.sub(r"[^A-Za-z0-9_.-]", "_", u)
    # reserve room for tenant + "__"
    max_u = max(1, 64 - len(t) - 2)
    scoped = f"{t}__{u[:max_u]}"
    return scoped[:64]


def set_request_context(tenant_id: str | None, request_id: str | None) -> tuple:
    t = _tenant_var.set(tenant_id)
    r = _request_id_var.set(request_id)
    return t, r


def reset_request_context(tokens: tuple) -> None:
    t, r = tokens
    _tenant_var.reset(t)
    _request_id_var.reset(r)


def get_tenant_id() -> str | None:
    return _tenant_var.get()


def get_request_id() -> str | None:
    return _request_id_var.get()
