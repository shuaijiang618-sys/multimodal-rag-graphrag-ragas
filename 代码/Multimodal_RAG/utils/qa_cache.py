"""In-process QA answer cache with tenant-scoped keys (Plan D8–D11)."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from typing import Optional

from utils.settings import get_settings

log = logging.getLogger(__name__)

_WS = re.compile(r"\s+")


def normalize_query(query: str) -> str:
    return _WS.sub(" ", (query or "").strip())


def make_cache_key(tenant_id: str, user_id: str, modality: str, query: str) -> str:
    raw = f"{tenant_id}\0{user_id}\0{modality}\0{normalize_query(query)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class QaCache:
    def __init__(self, ttl_seconds: int | None = None) -> None:
        s = get_settings()
        self._ttl = int(ttl_seconds if ttl_seconds is not None else s.mw_cache_ttl_seconds)
        self._lock = threading.RLock()
        self._store: dict[str, tuple[object, float]] = {}
        self._fault = False

    def set_fault(self, fault: bool = True) -> None:
        self._fault = bool(fault)

    def get(
        self,
        tenant_id: str,
        user_id: str,
        modality: str,
        query: str,
    ) -> Optional[object]:
        if self._fault:
            log.warning("[mw-cache] result=fault")
            return None
        try:
            key = make_cache_key(tenant_id, user_id, modality, query)
            now = time.time()
            with self._lock:
                item = self._store.get(key)
                if item is None:
                    return None
                value, expire_at = item
                if now >= expire_at:
                    del self._store[key]
                    return None
                return value
        except Exception:
            log.warning("[mw-cache] result=fault")
            return None

    def set(
        self,
        tenant_id: str,
        user_id: str,
        modality: str,
        query: str,
        value: object,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        if self._fault:
            log.warning("[mw-cache] result=fault")
            return
        try:
            key = make_cache_key(tenant_id, user_id, modality, query)
            ttl = self._ttl if ttl_seconds is None else int(ttl_seconds)
            with self._lock:
                self._store[key] = (value, time.time() + max(ttl, 0))
        except Exception:
            log.warning("[mw-cache] result=fault")

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_cache: QaCache | None = None
_cache_lock = threading.Lock()


def get_qa_cache() -> QaCache:
    global _cache
    with _cache_lock:
        if _cache is None:
            _cache = QaCache()
        return _cache


def reset_for_tests(
    *,
    ttl_seconds: int | None = None,
    fault: bool = False,
) -> QaCache:
    global _cache
    with _cache_lock:
        _cache = QaCache(ttl_seconds=ttl_seconds)
        _cache.set_fault(fault)
        return _cache
