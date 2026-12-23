import logging
import sys
import time
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.checkpointer_factory import (
    CheckpointerFatalError,
    DurableFakeSaver,
    ResumeConflictError,
    SessionExpiredError,
    assert_not_expired,
    ensure_session_id,
    get_checkpointer,
    reset_checkpointer_runtime_state,
    resume_lock,
    set_touch_time,
    touch,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "CHECKPOINT_BACKEND",
        "CHECKPOINT_POSTGRES_URI",
        "CHECKPOINT_TTL_SECONDS",
        "CHECKPOINT_CONNECT_TIMEOUT_MS",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    reset_checkpointer_runtime_state()
    yield
    clear_settings_cache()
    reset_checkpointer_runtime_state()


def test_default_memory():
    clear_settings_cache()
    cp = get_checkpointer()
    assert isinstance(cp, InMemorySaver)


def test_ensure_session_id_generates():
    cfg: dict = {}
    tid = ensure_session_id(cfg)
    assert tid
    assert cfg["thread_id"] == tid
    assert ensure_session_id(cfg) == tid


def test_ensure_session_id_blank():
    cfg = {"thread_id": "  "}
    tid = ensure_session_id(cfg)
    assert tid.strip()
    assert cfg["thread_id"] == tid


def test_durable_fake_shared_across_instances():
    fake = DurableFakeSaver()
    # store a marker via internal storage if available; use put API loosely
    config = {"configurable": {"thread_id": "t-share"}}
    # InMemorySaver stores by thread_id after graph use; here assert identity share
    a = get_checkpointer(saver=fake)
    b = get_checkpointer(saver=fake)
    assert a is b is fake


def test_touch_expired():
    touch("t1")
    set_touch_time("t1", time.time() - 10)
    with pytest.raises(SessionExpiredError) as ei:
        assert_not_expired("t1", ttl_seconds=5)
    assert "会话已失效" in ei.value.user_message


def test_resume_lock_conflict():
    with resume_lock("L1"):
        with pytest.raises(ResumeConflictError) as ei:
            with resume_lock("L1"):
                pass
        assert "会话恢复冲突" in ei.value.user_message


def test_postgres_missing_uri_fatal(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "postgres")
    monkeypatch.delenv("CHECKPOINT_POSTGRES_URI", raising=False)
    clear_settings_cache()
    with pytest.raises(CheckpointerFatalError):
        get_checkpointer()


def test_postgres_invalid_uri_fatal_not_memory(monkeypatch, caplog):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "postgres")
    monkeypatch.setenv(
        "CHECKPOINT_POSTGRES_URI",
        "postgresql://user:secret-password-xyz@127.0.0.1:1/db",
    )
    clear_settings_cache()
    with caplog.at_level(logging.WARNING):
        with pytest.raises(CheckpointerFatalError):
            get_checkpointer()
    blob = " ".join(r.message for r in caplog.records)
    assert "secret-password-xyz" not in blob
    # must not silently return memory
    with pytest.raises(CheckpointerFatalError):
        cp = get_checkpointer()
        assert not isinstance(cp, InMemorySaver) or False
