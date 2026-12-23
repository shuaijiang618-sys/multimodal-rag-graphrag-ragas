import logging
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.prepare_context_node import (
    FakeContextSummarizer,
    prepare_context_node,
    set_context_summarizer,
)
from utils.context_budget import count_turns
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("CTX_WINDOW_TURNS", raising=False)
    monkeypatch.setenv("CTX_WINDOW_TURNS", "2")
    clear_settings_cache()
    set_context_summarizer(None)
    yield
    set_context_summarizer(None)
    clear_settings_cache()


def _hist(n):
    out = []
    for i in range(n):
        out.append(HumanMessage(content=f"q{i}"))
        out.append(AIMessage(content=f"a{i}"))
    return out


def _packed(msgs):
    return [m for m in msgs if not isinstance(m, RemoveMessage)]


def test_under_window_no_summarizer_call():
    fake = FakeContextSummarizer()
    set_context_summarizer(fake)
    out = prepare_context_node({"messages": _hist(2)})
    assert fake.calls == 0
    assert out["ctx_budget_applied"] is True
    assert isinstance(out["messages"][0], RemoveMessage)
    assert count_turns(_packed(out["messages"])) <= 2


def test_overflow_summarizes_and_bounds():
    fake = FakeContextSummarizer("早期讨论 Flink")
    set_context_summarizer(fake)
    out = prepare_context_node({"messages": _hist(4)})
    assert fake.calls == 1
    assert out["session_summary"] == "早期讨论 Flink"
    packed = _packed(out["messages"])
    assert isinstance(packed[0], SystemMessage)
    assert count_turns([m for m in packed if not isinstance(m, SystemMessage)]) == 2


def test_second_overflow_still_bounded():
    fake = FakeContextSummarizer("s1")
    set_context_summarizer(fake)
    out1 = prepare_context_node({"messages": _hist(4)})
    msgs = _packed(out1["messages"]) + [HumanMessage(content="qX"), AIMessage(content="aX")]
    fake2 = FakeContextSummarizer("s2")
    set_context_summarizer(fake2)
    out2 = prepare_context_node({"messages": msgs, "session_summary": out1["session_summary"]})
    non_sys = [m for m in _packed(out2["messages"]) if not isinstance(m, SystemMessage)]
    assert count_turns(non_sys) <= 2


def test_summary_failure_bounded(caplog):
    set_context_summarizer(FakeContextSummarizer(error=RuntimeError("boom")))
    with caplog.at_level(logging.WARNING):
        out = prepare_context_node({"messages": _hist(5), "session_summary": "旧摘要"})
    assert out["ctx_budget_applied"] is True
    non_sys = [m for m in _packed(out["messages"]) if not isinstance(m, SystemMessage)]
    assert count_turns(non_sys) <= 2
    assert out["session_summary"] == "旧摘要"
    assert any("[ctx-summary-degraded]" in r.message for r in caplog.records)
