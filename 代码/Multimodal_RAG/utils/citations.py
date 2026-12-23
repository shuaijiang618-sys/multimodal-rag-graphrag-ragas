"""Unified citations for vector / graph evidence (Plan D6–D8)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Literal


@dataclass
class Citation:
    source_type: Literal["vector", "graph"]
    id_or_key: str
    snippet: str


def _snip(text: Any, limit: int = 200) -> str:
    s = "" if text is None else str(text)
    return s if len(s) <= limit else s[:limit]


def citations_from_vector_docs(docs: list[dict] | None) -> list[Citation]:
    out: list[Citation] = []
    for i, doc in enumerate(docs or []):
        if not isinstance(doc, dict):
            continue
        key = doc.get("filename")
        if key is None:
            key = doc.get("id")
        if key is None:
            key = doc.get("doc_id")
        if key is None:
            key = f"vector_anon_{i}"
        out.append(
            Citation(
                source_type="vector",
                id_or_key=str(key),
                snippet=_snip(doc.get("text")),
            )
        )
    return out


def citations_from_graph_evidence(evidence: list[Any] | None) -> list[Citation]:
    out: list[Citation] = []
    for item in evidence or []:
        if isinstance(item, dict):
            key = item.get("id_or_key")
            snippet = item.get("snippet")
        else:
            key = getattr(item, "id_or_key", None)
            snippet = getattr(item, "snippet", None)
        if key is None or str(key).strip() == "":
            continue
        out.append(
            Citation(
                source_type="graph",
                id_or_key=str(key),
                snippet="" if snippet is None else str(snippet),
            )
        )
    return out


def merge_citations(*lists: Iterable[Citation]) -> list[Citation]:
    seen: set[tuple[str, str]] = set()
    out: list[Citation] = []
    for lst in lists:
        for c in lst or []:
            key = (c.source_type, c.id_or_key)
            if key in seen:
                continue
            seen.add(key)
            out.append(c)
    return out


def citation_to_dict(c: Citation) -> dict[str, str]:
    return {
        "source_type": c.source_type,
        "id_or_key": c.id_or_key,
        "snippet": c.snippet,
    }
