"""Long-term memory write gates, TTL filter helpers, Fake store (Plan D18–D24)."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from utils.context_budget import normalize_memory_text
from utils.filter_safety import build_user_eq_filter
from utils.settings import Settings, get_settings

log = logging.getLogger(__name__)

_store_override: Optional["LongTermMemoryStore"] = None


def set_long_term_memory_store(store: Optional["LongTermMemoryStore"]) -> None:
    global _store_override
    _store_override = store


@dataclass
class MemoryRecord:
    id: str
    user: str
    text: str
    timestamp_ms: int
    message_type: str = "AIMessage"
    normalized: str = ""


class LongTermMemoryStore(Protocol):
    def insert(self, user: str, text: str, timestamp_ms: int, message_type: str) -> str:
        ...

    def find_unexpired_by_normalized(
        self, user: str, normalized: str, cutoff_ms: int
    ) -> MemoryRecord | None:
        ...

    def refresh_timestamp(self, record_id: str, timestamp_ms: int) -> None:
        ...

    def list_for_user(self, user: str, cutoff_ms: int | None = None) -> list[MemoryRecord]:
        ...


@dataclass
class FakeLongTermMemory:
    records: list[MemoryRecord] = field(default_factory=list)
    _seq: int = 0

    def insert(self, user: str, text: str, timestamp_ms: int, message_type: str) -> str:
        self._seq += 1
        rid = str(self._seq)
        self.records.append(
            MemoryRecord(
                id=rid,
                user=user,
                text=text,
                timestamp_ms=timestamp_ms,
                message_type=message_type,
                normalized=normalize_memory_text(text),
            )
        )
        return rid

    def find_unexpired_by_normalized(
        self, user: str, normalized: str, cutoff_ms: int
    ) -> MemoryRecord | None:
        for r in self.records:
            if r.user != user:
                continue
            if r.timestamp_ms < cutoff_ms:
                continue
            if r.normalized == normalized:
                return r
        return None

    def refresh_timestamp(self, record_id: str, timestamp_ms: int) -> None:
        for r in self.records:
            if r.id == record_id:
                r.timestamp_ms = timestamp_ms
                return

    def list_for_user(self, user: str, cutoff_ms: int | None = None) -> list[MemoryRecord]:
        out = []
        for r in self.records:
            if r.user != user:
                continue
            if cutoff_ms is not None and r.timestamp_ms < cutoff_ms:
                continue
            out.append(r)
        return out


def build_context_time_filter(now_ms: int, ttl_seconds: int) -> str:
    """Lower bound on timestamp (integer ms); safe to AND with user filter."""
    ttl_ms = max(int(ttl_seconds), 0) * 1000
    cutoff = int(now_ms) - ttl_ms
    return f"timestamp >= {cutoff}"


def combine_user_and_ttl_filter(user_id: str | None, now_ms: int, ttl_seconds: int) -> str:
    user_expr = build_user_eq_filter(user_id)
    ttl_expr = build_context_time_filter(now_ms, ttl_seconds)
    return f"({user_expr}) and ({ttl_expr})"


def ttl_cutoff_ms(now_ms: int, ttl_seconds: int) -> int:
    return int(now_ms) - max(int(ttl_seconds), 0) * 1000


def should_write_long_term(
    state: dict[str, Any],
    settings: Settings | None = None,
) -> tuple[bool, str]:
    s = settings or get_settings()
    if state.get("skip_long_term_memory") is True:
        return False, "short_path"
    score = state.get("evaluate_score")
    if score is None:
        if not s.ctx_memory_write_without_score:
            return False, "no_score"
    else:
        try:
            if float(score) < float(s.ctx_memory_min_score):
                return False, "low_score"
        except (TypeError, ValueError):
            return False, "no_score"
    return True, "ok"


def write_long_term(
    *,
    text: str,
    user: str,
    state: dict[str, Any] | None = None,
    session_id: str | None = None,
    settings: Settings | None = None,
    store: LongTermMemoryStore | None = None,
    now_ms: int | None = None,
) -> dict[str, Any]:
    """Apply gates + dedup; store failures are swallowed (D24)."""
    s = settings or get_settings()
    st = state or {}
    ok, reason = should_write_long_term(st, s)
    if not ok:
        log.info("[ctx-memory-skip] reason=%s", reason)
        return {"written": False, "reason": reason}

    mem: LongTermMemoryStore | None = store if store is not None else _store_override
    ts = int(now_ms if now_ms is not None else time.time() * 1000)
    cutoff = ttl_cutoff_ms(ts, s.ctx_memory_ttl_seconds)
    norm = normalize_memory_text(text)
    message_type = f"AIMessage|{session_id}" if session_id else "AIMessage"

    try:
        if mem is not None:
            hit = mem.find_unexpired_by_normalized(user, norm, cutoff)
            if hit is not None:
                mem.refresh_timestamp(hit.id, ts)
                log.info("[ctx-memory-skip] reason=dedup refreshed")
                return {"written": False, "reason": "dedup", "refreshed": True}
            mem.insert(user, text, ts, message_type)
            return {"written": True, "reason": "ok"}

        # Production: best-effort dedup then async_insert
        try:
            dup = _milvus_find_duplicate(user, norm, cutoff)
            if dup is not None:
                _milvus_refresh_timestamp(dup, ts, user=user)
                log.info("[ctx-memory-skip] reason=dedup refreshed")
                return {"written": False, "reason": "dedup", "refreshed": True}
        except Exception as e:
            log.warning("[ctx-memory-skip] reason=dedup_error err=%s", e)
            return {"written": False, "reason": "dedup_error"}

        from graph.save_context import get_milvus_writer

        writer = get_milvus_writer()
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.create_task(
                    writer.async_insert(
                        context_text=text, user=user, message_type=message_type
                    )
                )
            else:
                loop.run_until_complete(
                    writer.async_insert(
                        context_text=text, user=user, message_type=message_type
                    )
                )
        except RuntimeError:
            asyncio.run(
                writer.async_insert(
                    context_text=text, user=user, message_type=message_type
                )
            )
        return {"written": True, "reason": "ok"}
    except Exception as e:
        log.warning("[ctx-memory-degraded] write failed: %s", e)
        return {"written": False, "reason": "write_error"}


def _milvus_find_duplicate(user: str, normalized: str, cutoff_ms: int) -> dict[str, Any] | None:
    from milvus_db.collections_operator import CONTEXT_COLLECTION_NAME, get_milvus_client

    client = get_milvus_client()
    expr = f'({build_user_eq_filter(user)}) and (timestamp >= {int(cutoff_ms)})'
    rows = client.query(
        collection_name=CONTEXT_COLLECTION_NAME,
        filter=expr,
        output_fields=["id", "context_text", "timestamp", "message_type", "user"],
        limit=50,
    )
    for row in rows or []:
        if normalize_memory_text(row.get("context_text")) == normalized:
            return row
    return None


def _milvus_refresh_timestamp(row: dict[str, Any], ts: int, user: str) -> None:
    from milvus_db.collections_operator import CONTEXT_COLLECTION_NAME, get_milvus_client
    from graph.save_context import get_milvus_writer

    client = get_milvus_client()
    rid = row.get("id")
    if rid is None:
        return
    text = row.get("context_text") or ""
    message_type = row.get("message_type") or "AIMessage"
    client.delete(collection_name=CONTEXT_COLLECTION_NAME, ids=[rid])
    writer = get_milvus_writer()
    writer._sync_insert(
        {
            "context_text": text,
            "user": user or row.get("user") or "",
            "timestamp": ts,
            "message_type": message_type,
            "context_dense": writer._get_dense_vector(text),
        }
    )
