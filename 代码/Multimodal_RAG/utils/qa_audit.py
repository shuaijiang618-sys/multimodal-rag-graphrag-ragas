"""Queryable in-process audit ring buffer (Plan D12–D14, D27)."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Any, Deque, Optional

from utils.settings import get_settings

log = logging.getLogger(__name__)

ACTIONS = frozenset(
    {
        "qa_start",
        "qa_end",
        "cache_hit",
        "cache_miss",
        "tool_result",
        "human_interrupt",
        "audit_degraded",
    }
)


class QaAuditBuffer:
    def __init__(self, capacity: int = 1000) -> None:
        self._capacity = capacity
        self._events: Deque[dict[str, Any]] = deque(maxlen=capacity)
        self._lock = threading.RLock()
        self._fault = False

    def set_fault(self, fault: bool = True) -> None:
        self._fault = bool(fault)

    def emit(
        self,
        action: str,
        *,
        tenant_id: str | None,
        result: str,
        request_id: str | None = None,
        detail: str | None = None,
    ) -> None:
        s = get_settings()
        if not s.mw_audit_enabled:
            return
        try:
            if self._fault:
                raise RuntimeError("audit fault")
            safe_detail = detail
            if safe_detail and "sk-" in safe_detail:
                safe_detail = "[redacted]"
            event = {
                "ts": time.time(),
                "action": action if action in ACTIONS else action,
                "tenant_id": tenant_id,
                "result": result,
                "request_id": request_id,
                "detail": safe_detail,
            }
            with self._lock:
                self._events.append(event)
            log.info(
                "[mw-audit] action=%s tenant=%s result=%s",
                action,
                tenant_id,
                result,
            )
        except Exception:
            log.warning("[mw-audit] result=degraded")
            try:
                with self._lock:
                    self._events.append(
                        {
                            "ts": time.time(),
                            "action": "audit_degraded",
                            "tenant_id": tenant_id,
                            "result": "degraded",
                            "request_id": request_id,
                            "detail": None,
                        }
                    )
            except Exception:
                log.warning("[mw-audit] result=degraded")

    def list_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_buffer: QaAuditBuffer | None = None
_buffer_lock = threading.Lock()


def get_audit_buffer() -> QaAuditBuffer:
    global _buffer
    with _buffer_lock:
        if _buffer is None:
            _buffer = QaAuditBuffer()
        return _buffer


def emit(
    action: str,
    *,
    tenant_id: str | None,
    result: str,
    request_id: str | None = None,
    detail: str | None = None,
) -> None:
    get_audit_buffer().emit(
        action,
        tenant_id=tenant_id,
        result=result,
        request_id=request_id,
        detail=detail,
    )


def list_events() -> list[dict[str, Any]]:
    return get_audit_buffer().list_events()


def reset_for_tests(*, capacity: int = 1000, fault: bool = False) -> QaAuditBuffer:
    global _buffer
    with _buffer_lock:
        _buffer = QaAuditBuffer(capacity=capacity)
        _buffer.set_fault(fault)
        return _buffer
