"""Query rewrite with injectable default normalizer (Plan D11–D13)."""

from __future__ import annotations

import logging
import re
from typing import Callable, Optional

log = logging.getLogger(__name__)

_WS = re.compile(r"\s+")
_rewriter: Optional[Callable[[str], str]] = None


def _default_rewrite(text: str) -> str:
    return _WS.sub(" ", (text or "").strip())


def set_rewriter_for_tests(fn: Callable[[str], str] | None) -> None:
    global _rewriter
    _rewriter = fn


def reset_for_tests() -> None:
    set_rewriter_for_tests(None)


def rewrite_query(text: str) -> str:
    original = text if text is not None else ""
    try:
        fn = _rewriter if _rewriter is not None else _default_rewrite
        out = fn(original)
        if out is None or str(out).strip() == "":
            return original
        return str(out)
    except Exception:
        log.warning("[retr-rewrite] result=degraded")
        return original
