"""Bounded timeout + retry for sync dependency calls (Plan D14–D16)."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any, Callable, Optional, TypeVar

from utils.settings import get_settings

log = logging.getLogger(__name__)

T = TypeVar("T")


class DependencyTimeoutError(Exception):
    def __init__(self, dep_name: str, timeout_ms: int):
        self.dep_name = dep_name
        self.timeout_ms = timeout_ms
        super().__init__(f"{dep_name} timed out after {timeout_ms}ms")


class DependencyExhaustedError(Exception):
    def __init__(self, dep_name: str, cause: BaseException):
        self.dep_name = dep_name
        self.cause = cause
        super().__init__(f"{dep_name} retries exhausted: {cause}")


def default_is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, DependencyTimeoutError):
        return True
    text = f"{type(exc).__name__} {exc}".lower()
    if any(x in text for x in ("401", "403", "unauthorized", "invalid api")):
        return False
    try:
        from utils.settings import ConfigMissingError
    except Exception:
        ConfigMissingError = ()  # type: ignore
    try:
        from utils.filter_safety import FilterValidationError
    except Exception:
        FilterValidationError = ()  # type: ignore
    if isinstance(exc, ConfigMissingError):
        return False
    if isinstance(exc, FilterValidationError):
        return False
    if "429" in text:
        return True
    if any(f"{c}" in text for c in range(500, 600)) or "5xx" in text or "internal server" in text:
        return True
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    try:
        if status is not None:
            code = int(status)
            if code == 429 or 500 <= code <= 599:
                return True
            if code in (401, 403) or (400 <= code < 500):
                return False
    except (TypeError, ValueError):
        pass
    return False


def resilient_call(
    fn: Callable[[], T],
    *,
    timeout_ms: int,
    max_retries: int,
    dep_name: str,
    is_retryable: Optional[Callable[[BaseException], bool]] = None,
    backoff_ms: Optional[int] = None,
) -> T:
    retryable = is_retryable or default_is_retryable
    if backoff_ms is None:
        backoff_ms = get_settings().dep_retry_backoff_ms
    attempts = 1 + max(0, int(max_retries))
    last_exc: Optional[BaseException] = None
    timeout_s = max(timeout_ms, 1) / 1000.0

    for i in range(attempts):
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(fn)
                try:
                    return fut.result(timeout=timeout_s)
                except FuturesTimeout:
                    fut.cancel()
                    err = DependencyTimeoutError(dep_name, timeout_ms)
                    log.warning("[dep-timeout] dep=%s timeout_ms=%s", dep_name, timeout_ms)
                    raise err
        except BaseException as exc:
            last_exc = exc
            can_retry = retryable(exc) and i < attempts - 1
            if can_retry:
                log.warning(
                    "[dep-retry] dep=%s attempt=%s/%s err=%s",
                    dep_name,
                    i + 1,
                    attempts,
                    type(exc).__name__,
                )
                time.sleep(max(backoff_ms, 0) / 1000.0)
                continue
            if isinstance(exc, DependencyExhaustedError):
                raise
            if i >= attempts - 1 and retryable(exc):
                log.warning("[dep-exhausted] dep=%s", dep_name)
                raise DependencyExhaustedError(dep_name, exc) from exc
            raise

    assert last_exc is not None
    log.warning("[dep-exhausted] dep=%s", dep_name)
    raise DependencyExhaustedError(dep_name, last_exc) from last_exc
