"""Path jail: only read files under configured allowed roots (Plan D5–D6, D19–D22)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from utils.settings import get_settings

_USER_MSG_ROOTS = "允许读路径根未配置"
_USER_MSG_PATH = "路径不允许或无法读取"

_VALID_CODES = frozenset(
    {"roots_empty", "outside_root", "not_a_file", "not_found", "permission"}
)


class PathJailError(Exception):
    def __init__(self, code: str, message: str | None = None):
        if code not in _VALID_CODES:
            raise ValueError(f"invalid PathJailError code: {code}")
        self.code = code
        if message is None:
            message = _USER_MSG_ROOTS if code == "roots_empty" else _USER_MSG_PATH
        self.user_message = message
        super().__init__(message)


def get_allowed_read_roots(settings=None) -> list[Path]:
    s = settings or get_settings()
    return list(s.allowed_read_root_paths())


def _under_any_root(resolved: Path, roots: Iterable[Path]) -> Path | None:
    for r in roots:
        try:
            if resolved == r or resolved.is_relative_to(r):
                return r
        except (ValueError, OSError):
            continue
    return None


def assert_readable_path(path: str | Path, settings=None) -> Path:
    """Resolve path under allowed roots; return final real path of an existing file."""
    roots = get_allowed_read_roots(settings)
    if not roots:
        raise PathJailError("roots_empty")

    raw = Path(path).expanduser()
    if raw.is_absolute():
        candidates = [raw.resolve()]
    else:
        candidates = [(r / raw).resolve() for r in roots]

    last_in_root_missing = False
    for resolved in candidates:
        root = _under_any_root(resolved, roots)
        if root is None:
            continue
        try:
            if not resolved.exists():
                last_in_root_missing = True
                continue
            if not resolved.is_file():
                raise PathJailError("not_a_file")
            final = resolved.resolve()
            if _under_any_root(final, roots) is None:
                raise PathJailError("outside_root")
            return final
        except PermissionError as e:
            raise PathJailError("permission") from e

    if last_in_root_missing:
        raise PathJailError("not_found")
    raise PathJailError("outside_root")
