"""Checkpointer factory: memory / Postgres / DurableFake (Plan D6–D15)."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from langgraph.checkpoint.memory import InMemorySaver

from utils.settings import clear_settings_cache, get_settings, safe_error_message

log = logging.getLogger(__name__)

USER_MSG_FATAL = "会话存储不可用，请稍后重试或联系运维"
USER_MSG_EXPIRED = "会话已失效"
USER_MSG_CONFLICT = "会话恢复冲突，请重试"


class CheckpointerFatalError(Exception):
    def __init__(self, message: str = USER_MSG_FATAL):
        self.user_message = USER_MSG_FATAL
        super().__init__(message)


class SessionExpiredError(Exception):
    def __init__(self, message: str = USER_MSG_EXPIRED):
        self.user_message = USER_MSG_EXPIRED
        super().__init__(message)


class ResumeConflictError(Exception):
    def __init__(self, message: str = USER_MSG_CONFLICT):
        self.user_message = USER_MSG_CONFLICT
        super().__init__(message)


class DurableFakeSaver(InMemorySaver):
    """In-process saver shared across Graph instances (AC-C1 / H1 test stand-in)."""


# --- TTL touch store (D10) ---
_touch_lock = threading.Lock()
_touch_times: dict[str, float] = {}

# --- resume locks (D11): memory/fake ---
_resume_locks_guard = threading.Lock()
_resume_locks: dict[str, threading.Lock] = {}
_held_by: dict[str, int] = {}  # thread_id -> owning threading.get_ident()

# postgres advisory connection (lazy)
_pg_pool: Any = None


def reset_checkpointer_runtime_state() -> None:
    """Test helper: clear TTL + lock maps (not production)."""
    with _touch_lock:
        _touch_times.clear()
    with _resume_locks_guard:
        _resume_locks.clear()
        _held_by.clear()


def ensure_session_id(configurable: dict | None) -> str:
    """Ensure configurable['thread_id']; generate UUID if missing/blank (D9)."""
    cfg = configurable if configurable is not None else {}
    tid = cfg.get("thread_id")
    if tid is None or (isinstance(tid, str) and not tid.strip()):
        tid = str(uuid.uuid4())
        cfg["thread_id"] = tid
        log.info("generated new thread_id=%s", tid)
    else:
        tid = str(tid).strip()
        cfg["thread_id"] = tid
    return tid


def touch(thread_id: str, when: float | None = None) -> None:
    with _touch_lock:
        _touch_times[thread_id] = when if when is not None else time.time()


def set_touch_time(thread_id: str, updated_at: float) -> None:
    """Test helper: backdate touch timestamp."""
    with _touch_lock:
        _touch_times[thread_id] = updated_at


def assert_not_expired(thread_id: str, ttl_seconds: int | None = None) -> None:
    s = get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else s.checkpoint_ttl_seconds
    with _touch_lock:
        ts = _touch_times.get(thread_id)
    if ts is None:
        # No touch yet: treat as not expired (new / first resume before first touch).
        # Missing checkpoint itself is handled by graph get_state.
        return
    if time.time() - ts > ttl:
        log.warning("[checkpointer-expired] thread_id=%s", thread_id)
        raise SessionExpiredError()


def _get_thread_lock(thread_id: str) -> threading.Lock:
    with _resume_locks_guard:
        if thread_id not in _resume_locks:
            _resume_locks[thread_id] = threading.Lock()
        return _resume_locks[thread_id]


@contextmanager
def resume_lock(thread_id: str) -> Iterator[None]:
    """Exclusive resume lock per thread_id (D11)."""
    s = get_settings()
    if s.checkpoint_backend == "postgres" and _pg_pool is not None:
        with _pg_advisory_lock(thread_id):
            yield
        return

    lock = _get_thread_lock(thread_id)
    ident = threading.get_ident()
    acquired = lock.acquire(blocking=False)
    if not acquired:
        log.warning("[checkpointer-conflict] thread_id=%s", thread_id)
        raise ResumeConflictError()
    with _resume_locks_guard:
        _held_by[thread_id] = ident
    try:
        yield
    finally:
        with _resume_locks_guard:
            _held_by.pop(thread_id, None)
        lock.release()


@contextmanager
def _pg_advisory_lock(thread_id: str) -> Iterator[None]:
    assert _pg_pool is not None
    try:
        with _pg_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (thread_id,))
                row = cur.fetchone()
                ok = bool(row and row[0])
            if not ok:
                log.warning("[checkpointer-conflict] thread_id=%s", thread_id)
                raise ResumeConflictError()
            try:
                yield
            finally:
                with conn.cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(hashtext(%s))", (thread_id,))
    except ResumeConflictError:
        raise
    except Exception as e:
        log.warning("[checkpointer-fatal] advisory lock failed: %s", safe_error_message(e))
        raise CheckpointerFatalError(safe_error_message(e)) from e


def _redact_uri(uri: str) -> str:
    # hide password segment user:pass@ → user:[REDACTED]@
    if "@" not in uri:
        return "[REDACTED_URI]"
    try:
        left, right = uri.rsplit("@", 1)
        if "://" in left:
            scheme, rest = left.split("://", 1)
            if ":" in rest:
                user = rest.split(":", 1)[0]
                return f"{scheme}://{user}:[REDACTED]@{right}"
        return f"[REDACTED]@{right}"
    except Exception:
        return "[REDACTED_URI]"


def _build_postgres_saver(uri: str, timeout_ms: int) -> Any:
    global _pg_pool
    try:
        from langgraph.checkpoint.postgres import PostgresSaver  # type: ignore
        from psycopg_pool import ConnectionPool  # type: ignore
    except Exception as e:
        log.warning("[checkpointer-fatal] import failed: %s", safe_error_message(e))
        raise CheckpointerFatalError() from e

    timeout_s = max(timeout_ms / 1000.0, 0.1)
    try:
        pool = ConnectionPool(
            conninfo=uri,
            kwargs={"autocommit": True, "prepare_threshold": 0},
            min_size=1,
            max_size=5,
            timeout=timeout_s,
        )
        # ping
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
        saver = PostgresSaver(pool)
        if hasattr(saver, "setup"):
            saver.setup()
        _pg_pool = pool
        return saver
    except CheckpointerFatalError:
        raise
    except Exception as e:
        msg = safe_error_message(e)
        # ensure password from uri never logged
        log.warning(
            "[checkpointer-fatal] postgres init failed uri=%s err=%s",
            _redact_uri(uri),
            msg,
        )
        if "secret" in uri.lower() or "password" in uri.lower():
            # belt: never include raw uri
            pass
        raise CheckpointerFatalError() from e


def get_checkpointer(*, saver: Any | None = None) -> Any:
    """Return checkpointer for compile (D7/D13). Inject saver for tests."""
    global _pg_pool
    if saver is not None:
        return saver

    s = get_settings()
    backend = s.checkpoint_backend

    if backend == "memory":
        _pg_pool = None
        return InMemorySaver()

    if backend == "postgres":
        uri = s.checkpoint_postgres_uri
        if not uri:
            log.warning("[checkpointer-fatal] missing CHECKPOINT_POSTGRES_URI")
            raise CheckpointerFatalError()
        return _build_postgres_saver(uri, s.checkpoint_connect_timeout_ms)

    # Should be unreachable if Settings validates; still hard-fail.
    log.warning("[checkpointer-fatal] invalid backend=%r", backend)
    raise CheckpointerFatalError()
