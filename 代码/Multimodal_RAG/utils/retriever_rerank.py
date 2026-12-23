"""Hit dataclass and score-based rerank (Plan D14–D16, D20)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Optional

log = logging.getLogger(__name__)

_reranker: Optional[Callable[[str, list["Hit"]], list["Hit"]]] = None


@dataclass
class Hit:
    doc_id: str
    text: str
    score: float = 0.0


def _default_rerank(query: str, hits: list[Hit]) -> list[Hit]:
    _ = query
    if not hits:
        return []
    # stable sort by score desc
    indexed = list(enumerate(hits))
    indexed.sort(key=lambda pair: (-pair[1].score, pair[0]))
    return [h for _, h in indexed]


def set_reranker_for_tests(
    fn: Callable[[str, list[Hit]], list[Hit]] | None,
) -> None:
    global _reranker
    _reranker = fn


def reset_for_tests() -> None:
    set_reranker_for_tests(None)


def rerank(query: str, hits: list[Hit]) -> list[Hit]:
    try:
        fn = _reranker if _reranker is not None else _default_rerank
        out = fn(query, hits)
        if out is None:
            return list(hits)
        # D20: must not introduce new doc_ids
        allowed = {h.doc_id for h in hits}
        filtered = [h for h in out if h.doc_id in allowed]
        return filtered
    except Exception:
        log.warning("[retr-rerank] result=degraded")
        return list(hits)
