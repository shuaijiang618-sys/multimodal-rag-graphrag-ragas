"""Process-local admission: user rate window + global concurrency (Plan D5–D11)."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from utils.settings import get_settings

log = logging.getLogger(__name__)

OVERLOAD_USER_MESSAGE = "系统繁忙，请稍后再试。"


class RateLimitedError(Exception):
    def __init__(self, reason: str, message: str = OVERLOAD_USER_MESSAGE):
        self.reason = reason
        self.user_message = message
        super().__init__(message)


class AdmissionTicket:
    def __init__(self, controller: "AdmissionController"):
        self._controller = controller
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        self._controller._release_slot()


class AdmissionController:
    def __init__(
        self,
        global_concurrency: Optional[int] = None,
        user_max: Optional[int] = None,
        window_seconds: Optional[int] = None,
    ):
        settings = get_settings()
        self._g = global_concurrency if global_concurrency is not None else settings.rate_limit_global_concurrency
        self._user_max = user_max if user_max is not None else settings.rate_limit_user_max
        self._window = window_seconds if window_seconds is not None else settings.rate_limit_user_window_seconds
        self._sem = threading.BoundedSemaphore(self._g)
        self._windows: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _normalize_user(self, user_id: str) -> str:
        if user_id is None:
            return ""
        return str(user_id).strip()

    def try_enter(self, user_id: str) -> AdmissionTicket:
        try:
            user = self._normalize_user(user_id)
            now = time.monotonic()
            with self._lock:
                q = self._windows[user]
                while q and (now - q[0]) >= self._window:
                    q.popleft()
                if len(q) >= self._user_max:
                    log.warning("[rate-limit] reason=user_rate user=%s", user)
                    raise RateLimitedError("user_rate")
                if not self._sem.acquire(blocking=False):
                    log.warning("[rate-limit] reason=global_concurrency user=%s", user)
                    raise RateLimitedError("global_concurrency")
                q.append(now)
            return AdmissionTicket(self)
        except RateLimitedError:
            raise
        except Exception:
            log.exception("[rate-limit] reason=controller_fault")
            raise RateLimitedError("controller_fault")

    def _release_slot(self) -> None:
        try:
            self._sem.release()
        except ValueError:
            log.warning("[rate-limit] reason=controller_fault release_overflow")


_controller: Optional[AdmissionController] = None
_controller_lock = threading.Lock()


def get_admission_controller() -> AdmissionController:
    global _controller
    with _controller_lock:
        if _controller is None:
            _controller = AdmissionController()
        return _controller


def reset_for_tests(
    global_concurrency: Optional[int] = None,
    user_max: Optional[int] = None,
    window_seconds: Optional[int] = None,
) -> AdmissionController:
    """Replace singleton for tests (Plan D23)."""
    global _controller
    with _controller_lock:
        _controller = AdmissionController(
            global_concurrency=global_concurrency,
            user_max=user_max,
            window_seconds=window_seconds,
        )
        return _controller
