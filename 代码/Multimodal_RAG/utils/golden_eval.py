"""Offline golden-set evaluation (Plan D5–D10)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from utils.settings import PROJECT_ROOT, get_settings

log = logging.getLogger(__name__)


class SupportsSearch(Protocol):
    def search(self, query: str, *, top_k: int) -> list[Any]: ...


@dataclass
class Failure:
    case_id: str
    reason: str


@dataclass
class EvalReport:
    passed: bool
    total: int
    failures: list[Failure] = field(default_factory=list)


def _resolve_golden_path(path: str | Path | None) -> Path:
    s = get_settings()
    raw = path if path is not None else s.golden_set_path
    p = Path(raw)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return p


def load_golden_set(path: str | Path | None = None) -> list[dict]:
    p = _resolve_golden_path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("golden set must be a JSON array")
    return data


def _hit_doc_id(hit: Any) -> str | None:
    if hit is None:
        return None
    if isinstance(hit, dict):
        for k in ("doc_id", "id", "pk", "filename"):
            if hit.get(k) is not None:
                return str(hit.get(k))
        return None
    for k in ("doc_id", "id", "pk", "filename"):
        if hasattr(hit, k):
            v = getattr(hit, k)
            if v is not None:
                return str(v)
    return None


def run_golden_eval(
    retriever: SupportsSearch | Callable[..., list[Any]],
    *,
    path: str | Path | None = None,
) -> EvalReport:
    cases = load_golden_set(path)
    s = get_settings()
    failures: list[Failure] = []
    for case in cases:
        cid = str(case.get("id", ""))
        query = case.get("query")
        expected = case.get("expected_ids")
        if not cid or not isinstance(query, str) or not expected:
            failures.append(Failure(case_id=cid or "?", reason="bad_case"))
            continue
        top_k = int(case.get("top_k") or s.retr_top_k)
        try:
            if callable(retriever) and not hasattr(retriever, "search"):
                hits = retriever(query, top_k=top_k)
            else:
                hits = retriever.search(query, top_k=top_k)  # type: ignore[union-attr]
        except Exception:
            log.warning("[golden-eval] case=%s reason=empty_hits", cid)
            failures.append(Failure(case_id=cid, reason="empty_hits"))
            continue
        if not hits:
            failures.append(Failure(case_id=cid, reason="empty_hits"))
            continue
        got = {_hit_doc_id(h) for h in hits[:top_k]}
        got.discard(None)
        if not any(eid in got for eid in expected):
            log.warning("[golden-eval] case=%s reason=miss_expected", cid)
            failures.append(Failure(case_id=cid, reason="miss_expected"))
    total = len(cases)
    return EvalReport(passed=len(failures) == 0, total=total, failures=failures)
