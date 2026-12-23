"""AC-C4 / P1 / P2 / E-3."""
import logging
import sys
import time
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.constants import END, START
from langgraph.graph import StateGraph
from typing_extensions import TypedDict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.checkpointer_factory import (
    CheckpointerFatalError,
    DurableFakeSaver,
    SessionExpiredError,
    assert_not_expired,
    get_checkpointer,
    reset_checkpointer_runtime_state,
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
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    reset_checkpointer_runtime_state()
    yield
    clear_settings_cache()
    reset_checkpointer_runtime_state()


def test_c4_expired_session():
    touch("exp1")
    set_touch_time("exp1", time.time() - 100)
    with pytest.raises(SessionExpiredError) as ei:
        assert_not_expired("exp1", ttl_seconds=10)
    assert "会话已失效" in ei.value.user_message


def test_p2_postgres_bad_uri_fatal(monkeypatch):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "postgres")
    monkeypatch.setenv(
        "CHECKPOINT_POSTGRES_URI",
        "postgresql://u:secret-leak-token@127.0.0.1:59999/none",
    )
    clear_settings_cache()
    with pytest.raises(CheckpointerFatalError):
        cp = get_checkpointer()
        assert not isinstance(cp, InMemorySaver)


def test_p1_no_password_in_logs(monkeypatch, caplog):
    monkeypatch.setenv("CHECKPOINT_BACKEND", "postgres")
    monkeypatch.setenv(
        "CHECKPOINT_POSTGRES_URI",
        "postgresql://u:secret-leak-token@127.0.0.1:59999/none",
    )
    clear_settings_cache()
    with caplog.at_level(logging.WARNING):
        with pytest.raises(CheckpointerFatalError):
            get_checkpointer()
    joined = " ".join(r.message for r in caplog.records)
    assert "secret-leak-token" not in joined


class S(TypedDict):
    n: int


def test_e3_missing_thread_no_blank_success():
    fake = DurableFakeSaver()
    b = StateGraph(S)
    b.add_node("inc", lambda s: {"n": 1})
    b.add_edge(START, "inc")
    b.add_edge("inc", END)
    g = b.compile(checkpointer=fake, interrupt_before=["inc"])
    cfg = {"configurable": {"thread_id": "never-written"}}
    st = g.get_state(cfg)
    # no checkpoint → not a successful human-approval pending with values
    assert not st.next or st.values == {} or st.values.get("n") is None
