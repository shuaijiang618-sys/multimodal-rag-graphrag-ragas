"""Langfuse QA tracing: wrap_node + NoOp (Plan D6a/D7/D13)."""

from __future__ import annotations

import logging
import re
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

from utils.settings import get_settings, safe_error_message

log = logging.getLogger(__name__)

_SENSITIVE_RE = re.compile(
    r"(?i)(api[_-]?key|password|authorization|secret)\s*[:=]\s*['\"]?([^\s'\"]+)"
)

_current_span: ContextVar["SpanRecord | None"] = ContextVar("langfuse_current_span", default=None)
_current_trace_id: ContextVar[str | None] = ContextVar("langfuse_current_trace_id", default=None)
_active_tracer: ContextVar["Tracer | None"] = ContextVar("langfuse_active_tracer", default=None)

F = TypeVar("F", bound=Callable[..., Any])


@dataclass
class SpanRecord:
    name: str
    trace_id: str
    status: str = "ok"
    attributes: dict[str, Any] = field(default_factory=dict)
    error_summary: str | None = None


@dataclass
class TraceRecord:
    name: str
    trace_id: str
    user_id: str
    session_id: str
    tags: list[str] = field(default_factory=list)
    spans: list[SpanRecord] = field(default_factory=list)


class MemoryRecorder:
    """In-memory recorder for tests (D23: assert traces length)."""

    def __init__(self) -> None:
        self.traces: list[TraceRecord] = []
        self.external_creates: int = 0
        self.feedbacks: list[dict[str, Any]] = []

    def create_trace(self, record: TraceRecord) -> None:
        self.traces.append(record)
        self.external_creates += 1


class Tracer:
    is_noop: bool = False

    def start_qa_trace(
        self,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        configurable: dict | None = None,
        state_user: str | None = None,
    ) -> str:
        raise NotImplementedError

    def end_qa_trace(self) -> None:
        raise NotImplementedError

    def begin_span(self, name: str) -> SpanRecord:
        raise NotImplementedError

    def end_span(self, span: SpanRecord) -> None:
        raise NotImplementedError


class NoOpTracer(Tracer):
    is_noop = True

    def __init__(self, recorder: MemoryRecorder | None = None):
        self.recorder = recorder or MemoryRecorder()

    def start_qa_trace(self, **kwargs: Any) -> str:
        # D13: NoOp does not create external traces
        tid = str(uuid.uuid4())
        _current_trace_id.set(tid)
        _active_tracer.set(self)
        return tid

    def end_qa_trace(self) -> None:
        _current_trace_id.set(None)
        _active_tracer.set(None)

    def begin_span(self, name: str) -> SpanRecord:
        tid = _current_trace_id.get() or "noop"
        span = SpanRecord(name=name, trace_id=tid)
        _current_span.set(span)
        return span

    def end_span(self, span: SpanRecord) -> None:
        _current_span.set(None)


class LangfuseTracer(Tracer):
    is_noop = False

    def __init__(self, recorder: MemoryRecorder | None = None, client: Any = None):
        self.recorder = recorder or MemoryRecorder()
        self.client = client
        self._trace: TraceRecord | None = None

    def start_qa_trace(
        self,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        configurable: dict | None = None,
        state_user: str | None = None,
    ) -> str:
        cfg = configurable or {}
        uid = resolve_user_id(cfg.get("user_name"), state_user or user_id)
        sid = session_id or cfg.get("thread_id") or str(uuid.uuid4())
        tag_list = list(tags or ["qa"])
        tid = str(uuid.uuid4())
        rec = TraceRecord(
            name="qa_request",
            trace_id=tid,
            user_id=uid,
            session_id=sid,
            tags=tag_list,
        )
        self.recorder.create_trace(rec)
        self._trace = rec
        _current_trace_id.set(tid)
        _active_tracer.set(self)
        return tid

    def end_qa_trace(self) -> None:
        self._trace = None
        _current_trace_id.set(None)
        _active_tracer.set(None)

    def begin_span(self, name: str) -> SpanRecord:
        tid = _current_trace_id.get() or "missing"
        span = SpanRecord(name=name, trace_id=tid)
        _current_span.set(span)
        return span

    def end_span(self, span: SpanRecord) -> None:
        if self._trace and span.trace_id == self._trace.trace_id:
            self._trace.spans.append(span)
        _current_span.set(None)


def resolve_user_id(configurable_user_name: str | None, state_user: str | None = None) -> str:
    if configurable_user_name and str(configurable_user_name).strip():
        return str(configurable_user_name).strip()
    if state_user and str(state_user).strip():
        return str(state_user).strip()
    return "anonymous"


def redact_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    if _SENSITIVE_RE.search(value):
        return _SENSITIVE_RE.sub(r"\1=[REDACTED]", value)
    # also drop raw key-looking tokens
    lower = value.lower()
    if "sk-" in lower or "api_key" in lower:
        return "[REDACTED]"
    return value


def truncate_preview(text: str, limit: int = 200) -> str:
    if text is None:
        return ""
    s = str(text)
    if len(s) <= limit:
        return s
    return s[:limit] + "…"


def safe_span_attributes(attrs: dict[str, Any] | None) -> dict[str, Any]:
    if not attrs:
        return {}
    out: dict[str, Any] = {}
    settings = get_settings()
    forbidden_values = {
        v
        for v in (
            settings.openai_api_key,
            settings.alibaba_api_key,
            settings.zhipu_api_key,
            settings.milvus_password,
            settings.langfuse_secret_key,
            settings.langfuse_public_key,
        )
        if v
    }
    for k, v in attrs.items():
        if isinstance(v, str) and v in forbidden_values:
            out[k] = "[REDACTED]"
            continue
        if k == "hit_preview" and isinstance(v, list):
            out[k] = [truncate_preview(x, 200) for x in v]
        elif k == "hit_preview" and isinstance(v, str):
            out[k] = truncate_preview(v, 200)
        else:
            out[k] = redact_value(v)
    return out


def set_span_attributes(attrs: dict[str, Any]) -> None:
    span = _current_span.get()
    if span is None:
        return
    span.attributes.update(safe_span_attributes(attrs))


def _as_int(v: Any) -> int | None:
    try:
        if v is None:
            return None
        return int(v)
    except (TypeError, ValueError):
        return None


def extract_token_usage(result: Any) -> tuple[int, int] | None:
    """Parse tokens_in/out from LLM result (Plan D2)."""
    if result is None:
        return None
    usage_meta = getattr(result, "usage_metadata", None)
    if isinstance(usage_meta, dict):
        tin = _as_int(usage_meta.get("input_tokens"))
        tout = _as_int(usage_meta.get("output_tokens"))
        if tin is not None and tout is not None:
            return tin, tout
    meta = getattr(result, "response_metadata", None)
    if not isinstance(meta, dict):
        return None
    for key in ("token_usage", "usage"):
        block = meta.get(key)
        if not isinstance(block, dict):
            continue
        tin = _as_int(block.get("prompt_tokens"))
        tout = _as_int(block.get("completion_tokens"))
        if tin is not None and tout is not None:
            return tin, tout
    return None


def record_human_feedback(decision: str) -> None:
    """Append human_review feedback to active tracer recorder (Plan D8/D10/D11)."""
    try:
        normalized = str(decision).strip().lower()
        tid = _current_trace_id.get() or "unknown"
        tracer = _active_tracer.get()
        if tracer is None:
            return
        recorder = getattr(tracer, "recorder", None)
        if recorder is None:
            return
        feedbacks = getattr(recorder, "feedbacks", None)
        if feedbacks is None:
            return
        feedbacks.append(
            {"trace_id": tid, "decision": normalized, "name": "human_review"}
        )
    except Exception as e:
        log.warning(
            "[langfuse-degraded] feedback failed: %s", safe_error_message(e)
        )


def is_langfuse_enabled(settings=None) -> bool:
    s = settings or get_settings()
    return bool(s.enable_langfuse)


def get_tracer(
    *,
    recorder: MemoryRecorder | None = None,
    force_noop: bool = False,
    client: Any = None,
) -> Tracer:
    """Return LangfuseTracer or NoOpTracer (D9/D13)."""
    s = get_settings()
    if force_noop or not s.enable_langfuse:
        return NoOpTracer(recorder=recorder)
    if not s.langfuse_public_key or not s.langfuse_secret_key:
        log.warning("[langfuse-degraded] missing LANGFUSE_PUBLIC_KEY/SECRET_KEY")
        return NoOpTracer(recorder=recorder)
    try:
        # Prefer injectable client for tests; lazy real SDK optional
        if client is None and recorder is None:
            # Attempt real client init; on failure degrade
            try:
                from langfuse import Langfuse  # type: ignore

                client = Langfuse(
                    public_key=s.langfuse_public_key,
                    secret_key=s.langfuse_secret_key,
                    host=s.langfuse_host,
                    timeout=max(s.langfuse_timeout_ms / 1000.0, 0.1),
                )
            except Exception as e:
                log.warning("[langfuse-degraded] init failed: %s", safe_error_message(e))
                return NoOpTracer(recorder=recorder)
        return LangfuseTracer(recorder=recorder or MemoryRecorder(), client=client)
    except Exception as e:
        log.warning("[langfuse-degraded] %s", safe_error_message(e))
        return NoOpTracer(recorder=recorder)


def start_qa_trace(tracer: Tracer | None = None, **kwargs: Any) -> tuple[Tracer, str]:
    t = tracer or get_tracer()
    tid = t.start_qa_trace(**kwargs)
    return t, tid


def end_qa_trace(tracer: Tracer | None = None) -> None:
    t = tracer or _active_tracer.get()
    if t is None:
        return
    try:
        t.end_qa_trace()
    except Exception as e:
        log.warning("[langfuse-degraded] end/flush failed: %s", safe_error_message(e))


def wrap_node(span_name: str, fn: F | None = None):
    """Explicit node wrapper (D6a). Use wrap_node(name, fn) or @wrap_node(name)."""

    if fn is None:
        def _decorator(f: F) -> F:
            return wrap_node(span_name, f)  # type: ignore[return-value]
        return _decorator

    import asyncio
    import functools

    def _is_async_callable(obj: Any) -> bool:
        if asyncio.iscoroutinefunction(obj):
            return True
        call = getattr(obj, "__call__", None)
        return bool(call and asyncio.iscoroutinefunction(call))

    def _sync_wrapper(*args: Any, **kwargs: Any):
        tracer = _active_tracer.get() or NoOpTracer()
        span = tracer.begin_span(span_name)
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            span.status = "error"
            span.error_summary = safe_error_message(e)
            raise
        finally:
            tracer.end_span(span)

    async def _async_wrapper(*args: Any, **kwargs: Any):
        tracer = _active_tracer.get() or NoOpTracer()
        span = tracer.begin_span(span_name)
        try:
            return await fn(*args, **kwargs)
        except Exception as e:
            span.status = "error"
            span.error_summary = safe_error_message(e)
            raise
        finally:
            tracer.end_span(span)

    if _is_async_callable(fn):
        return functools.wraps(fn)(_async_wrapper) if hasattr(fn, "__name__") else _async_wrapper
    return functools.wraps(fn)(_sync_wrapper) if hasattr(fn, "__name__") else _sync_wrapper


@contextmanager
def qa_trace_scope(tracer: Tracer, **kwargs: Any):
    start_qa_trace(tracer, **kwargs)
    try:
        yield tracer
    finally:
        end_qa_trace(tracer)
