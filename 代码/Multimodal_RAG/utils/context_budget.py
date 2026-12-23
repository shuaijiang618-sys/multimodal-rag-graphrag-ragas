"""Short-context window packing and memory text normalization (Plan D7/D8/D14/D22)."""

from __future__ import annotations

import re
from typing import Any, Sequence

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

_WS_RE = re.compile(r"\s+")


def _is_human(msg: Any) -> bool:
    if isinstance(msg, HumanMessage):
        return True
    t = getattr(msg, "type", None)
    return t == "human"


def iter_turns(messages: Sequence[Any]) -> list[list[Any]]:
    """Split messages into turns starting at each Human message."""
    turns: list[list[Any]] = []
    current: list[Any] = []
    for m in messages:
        if _is_human(m):
            if current:
                turns.append(current)
            current = [m]
        else:
            if not current:
                # Leading non-human (e.g. prior system) — attach to a synthetic bucket
                current = [m]
            else:
                current.append(m)
    if current:
        turns.append(current)
    return turns


def split_window(messages: Sequence[Any], n: int) -> tuple[list[Any], list[Any]]:
    """Return (overflow_messages, recent_messages) by turn count."""
    if n <= 0:
        n = 1
    turns = iter_turns(list(messages))
    if len(turns) <= n:
        flat = [m for t in turns for m in t]
        return [], flat
    overflow_turns = turns[:-n]
    recent_turns = turns[-n:]
    overflow = [m for t in overflow_turns for m in t]
    recent = [m for t in recent_turns for m in t]
    return overflow, recent


def pack_short_context(
    messages: Sequence[Any],
    summary: str | None,
    n: int,
) -> list[Any]:
    """If summary non-empty, prepend SystemMessage; then last <=N turns."""
    _, recent = split_window(messages, n)
    out: list[Any] = []
    if summary and str(summary).strip():
        out.append(SystemMessage(content=f"会话摘要：{str(summary).strip()}"))
    out.extend(recent)
    return out


def normalize_memory_text(text: str | None) -> str:
    if text is None:
        return ""
    return _WS_RE.sub(" ", str(text).strip())


def truncate_summary(text: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    s = str(text or "")
    if len(s) <= max_chars:
        return s
    if max_chars <= 1:
        return "…"
    return s[: max_chars - 1] + "…"


def count_turns(messages: Sequence[Any]) -> int:
    return len(iter_turns(list(messages)))
