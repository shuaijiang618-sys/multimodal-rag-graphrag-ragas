"""Combo AC coverage for context window + long-term memory."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.intent_reply_nodes import chitchat_node, web_disabled_node
from graph.prepare_context_node import FakeContextSummarizer, prepare_context_node, set_context_summarizer
from utils.context_budget import count_turns
from utils.long_term_memory import FakeLongTermMemory, write_long_term
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("CTX_WINDOW_TURNS", "2")
    clear_settings_cache()
    set_context_summarizer(None)
    yield
    set_context_summarizer(None)
    clear_settings_cache()


def _hist(n):
    out = []
    for i in range(n):
        out += [HumanMessage(content=f"q{i}"), AIMessage(content=f"a{i}")]
    return out


def _packed(msgs):
    return [m for m in msgs if not isinstance(m, RemoveMessage)]


def test_w1_w2_s1_overflow_pack():
    set_context_summarizer(FakeContextSummarizer("摘要X"))
    out = prepare_context_node({"messages": _hist(5)})
    packed = _packed(out["messages"])
    assert isinstance(packed[0], SystemMessage)
    assert count_turns([m for m in packed if not isinstance(m, SystemMessage)]) == 2
    assert out["session_summary"] == "摘要X"


def test_s3_degraded(caplog):
    set_context_summarizer(FakeContextSummarizer(error=RuntimeError("x")))
    with caplog.at_level(logging.WARNING):
        out = prepare_context_node({"messages": _hist(4), "session_summary": "旧"})
    assert count_turns([m for m in _packed(out["messages"]) if not isinstance(m, SystemMessage)]) <= 2
    assert any("[ctx-summary-degraded]" in r.message for r in caplog.records)


def test_q2_short_path_no_write():
    store = FakeLongTermMemory()
    skip = chitchat_node({})
    r = write_long_term(
        text="hi",
        user="U",
        state={**skip, "evaluate_score": 0.99},
        store=store,
    )
    assert r["written"] is False
    assert web_disabled_node({}).get("skip_long_term_memory") is True


def test_q1_low_score_and_d1_dedup():
    store = FakeLongTermMemory()
    assert write_long_term(
        text="ans", user="U", state={"evaluate_score": 0.2}, store=store
    )["written"] is False
    write_long_term(
        text="ans", user="U", state={"evaluate_score": 0.9}, store=store, now_ms=1000
    )
    write_long_term(
        text="ans", user="U", state={"evaluate_score": 0.9}, store=store, now_ms=2000
    )
    assert len(store.records) == 1
