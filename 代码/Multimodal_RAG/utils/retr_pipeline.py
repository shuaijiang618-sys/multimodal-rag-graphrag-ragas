"""retrieve_with_rewrite_rerank pipeline (Plan D17)."""

from __future__ import annotations

from typing import Callable

from utils.query_rewrite import rewrite_query
from utils.retriever_rerank import Hit, rerank


def retrieve_with_rewrite_rerank(
    query: str,
    search_fn: Callable[[str], list[Hit]],
    *,
    rewrite_enabled: bool,
    rerank_enabled: bool,
    top_k: int,
) -> list[Hit]:
    q2 = rewrite_query(query) if rewrite_enabled else query
    if rewrite_enabled and (q2 is None or str(q2).strip() == ""):
        q2 = query
    hits = search_fn(q2) or []
    if rerank_enabled:
        hits = rerank(q2, hits)
    k = max(int(top_k), 0)
    return list(hits)[:k]
