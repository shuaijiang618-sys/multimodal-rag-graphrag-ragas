"""Safe user-id validation and Milvus user filter construction (Plan D1/D3/D7/D8)."""

from __future__ import annotations

import re

_USER_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_USER_MSG = "过滤条件非法或用户标识无效"


class FilterValidationError(Exception):
    def __init__(self, message: str = _USER_MSG):
        self.user_message = message
        super().__init__(message)


def validate_user_id(user_id: str | None) -> str:
    if user_id is None:
        raise FilterValidationError()
    cleaned = user_id.strip()
    if not cleaned:
        raise FilterValidationError()
    if len(cleaned) > 64:
        raise FilterValidationError()
    if not _USER_ID_RE.fullmatch(cleaned):
        raise FilterValidationError()
    return cleaned


def build_user_eq_filter(user_id: str | None) -> str:
    safe = validate_user_id(user_id)
    return f'user == "{safe}"'
