"""Tool sandbox: quota, concurrency, timeout, truncate (Plan D10–D15)."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict, deque
from typing import Callable, Deque, Dict, Optional

from utils.egress_policy import (
    EGRESS_DENY_USER_MESSAGE,
    EgressDeniedError,
    assert_egress_allowed,
)
from utils.resilient_call import (
    DependencyExhaustedError,
    DependencyTimeoutError,
    resilient_call,
)
from utils.settings import get_settings

log = logging.getLogger(__name__)

TOOL_QUOTA_USER_MESSAGE = "工具调用次数已达上限，请稍后再试。"
TOOL_CONCURRENCY_USER_MESSAGE = "工具繁忙，请稍后再试。"
TOOL_TIMEOUT_USER_MESSAGE = "工具调用超时或暂时不可用，请稍后再试。"
TRUNCATION_MARK = "…[tool-output-truncated]"


class ToolQuotaExceeded(Exception):
    pass


class ToolConcurrencyExceeded(Exception):
    pass


def truncate_output(text: str, max_bytes: int) -> str:
    raw = text if text is not None else ""
    data = raw.encode("utf-8")
    if len(data) <= max_bytes:
        return raw
    mark = TRUNCATION_MARK.encode("utf-8")
    budget = max(0, max_bytes - len(mark))
    cut = data[:budget]
    # avoid splitting mid-codepoint
    while cut and (cut[-1] & 0xC0) == 0x80:
        cut = cut[:-1]
    out = cut.decode("utf-8", errors="ignore") + TRUNCATION_MARK
    # ensure final size
    while len(out.encode("utf-8")) > max_bytes and out:
        out = out[:-1]
    log.warning("[tool-output-limit] truncated to %s bytes", max_bytes)
    return out


class ToolSandbox:
    def __init__(
        self,
        quota_max: Optional[int] = None,
        window_seconds: Optional[int] = None,
        concurrency: Optional[int] = None,
        output_max_bytes: Optional[int] = None,
        timeout_ms: Optional[int] = None,
    ):
        s = get_settings()
        self._quota_max = quota_max if quota_max is not None else s.tool_quota_user_max
        self._window = window_seconds if window_seconds is not None else s.tool_quota_window_seconds
        self._k = concurrency if concurrency is not None else s.tool_global_concurrency
        self._output_max = output_max_bytes if output_max_bytes is not None else s.tool_output_max_bytes
        self._timeout_ms = timeout_ms if timeout_ms is not None else s.tool_timeout_ms
        self._sem = threading.BoundedSemaphore(self._k)
        self._windows: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _check_quota(self, user_id: str) -> None:
        user = str(user_id or "").strip()
        now = time.monotonic()
        with self._lock:
            q = self._windows[user]
            while q and (now - q[0]) >= self._window:
                q.popleft()
            if len(q) >= self._quota_max:
                raise ToolQuotaExceeded()
            q.append(now)

    def _try_acquire(self) -> None:
        if not self._sem.acquire(blocking=False):
            raise ToolConcurrencyExceeded()

    def _release(self) -> None:
        try:
            self._sem.release()
        except ValueError:
            log.warning("[tool-concurrency] release_overflow")

    def run_tool(
        self,
        user_id: str,
        tool_name: str,
        fn: Callable[[], object],
        *,
        egress_host: str,
    ) -> str:
        def _audit(result_code: str) -> None:
            try:
                from utils.qa_audit import emit
                from utils.tenant_context import get_tenant_id

                emit(
                    "tool_result",
                    tenant_id=get_tenant_id() or "",
                    result=result_code,
                    detail=tool_name,
                )
            except Exception:
                pass

        try:
            assert_egress_allowed(egress_host)
        except EgressDeniedError as e:
            _audit("deny")
            return e.user_message or EGRESS_DENY_USER_MESSAGE

        try:
            self._check_quota(user_id)
        except ToolQuotaExceeded:
            log.warning("[tool-quota] user=%s tool=%s", user_id, tool_name)
            _audit("quota")
            return TOOL_QUOTA_USER_MESSAGE

        try:
            self._try_acquire()
        except ToolConcurrencyExceeded:
            log.warning("[tool-concurrency] tool=%s", tool_name)
            _audit("concurrency")
            return TOOL_CONCURRENCY_USER_MESSAGE

        try:
            s = get_settings()
            timeout_ms = min(self._timeout_ms, s.dep_timeout_web_ms)
            try:
                result = resilient_call(
                    fn,
                    timeout_ms=timeout_ms,
                    max_retries=s.dep_max_retries,
                    dep_name=f"tool:{tool_name}",
                )
            except (DependencyTimeoutError, DependencyExhaustedError):
                log.warning("[tool-timeout] tool=%s", tool_name)
                _audit("timeout")
                return TOOL_TIMEOUT_USER_MESSAGE
            except EgressDeniedError as e:
                _audit("deny")
                return e.user_message or EGRESS_DENY_USER_MESSAGE

            text = result if isinstance(result, str) else str(result)
            _audit("ok")
            return truncate_output(text, self._output_max)
        finally:
            self._release()

_sandbox: Optional[ToolSandbox] = None
_sandbox_lock = threading.Lock()


def get_tool_sandbox() -> ToolSandbox:
    global _sandbox
    with _sandbox_lock:
        if _sandbox is None:
            _sandbox = ToolSandbox()
        return _sandbox


def reset_for_tests(
    quota_max: Optional[int] = None,
    window_seconds: Optional[int] = None,
    concurrency: Optional[int] = None,
    output_max_bytes: Optional[int] = None,
    timeout_ms: Optional[int] = None,
) -> ToolSandbox:
    global _sandbox
    with _sandbox_lock:
        _sandbox = ToolSandbox(
            quota_max=quota_max,
            window_seconds=window_seconds,
            concurrency=concurrency,
            output_max_bytes=output_max_bytes,
            timeout_ms=timeout_ms,
        )
        return _sandbox


def run_tool(
    user_id: str,
    tool_name: str,
    fn: Callable[[], object],
    *,
    egress_host: str,
) -> str:
    return get_tool_sandbox().run_tool(user_id, tool_name, fn, egress_host=egress_host)
