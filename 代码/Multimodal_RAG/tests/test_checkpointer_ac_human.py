"""AC-H1 / H2 / H4 — interrupt resume across graph instances + resume_lock."""
import sys
from pathlib import Path

import pytest
from langgraph.constants import END, START
from langgraph.graph import StateGraph
from typing_extensions import TypedDict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.checkpointer_factory import (
    DurableFakeSaver,
    ResumeConflictError,
    resume_lock,
)
from utils.settings import clear_settings_cache


class HS(TypedDict, total=False):
    step: str
    human_answer: str


def node_a(state: HS) -> HS:
    return {"step": "a"}


def node_human(state: HS) -> HS:
    return {"step": "human_done", "human_answer": state.get("human_answer", "")}


def node_b(state: HS) -> HS:
    return {"step": "b"}


def _compile(saver):
    b = StateGraph(HS)
    b.add_node("a", node_a)
    b.add_node("human_approval", node_human)
    b.add_node("b", node_b)
    b.add_edge(START, "a")
    b.add_edge("a", "human_approval")
    b.add_edge("human_approval", "b")
    b.add_edge("b", END)
    return b.compile(checkpointer=saver, interrupt_before=["human_approval"])


def test_h1_h2_resume_across_new_graph_instances():
    fake = DurableFakeSaver()
    g1 = _compile(fake)
    cfg = {"configurable": {"thread_id": "h-resume"}}
    g1.invoke({}, cfg)
    st1 = g1.get_state(cfg)
    assert st1.next  # interrupted

    g2 = _compile(fake)
    st2 = g2.get_state(cfg)
    assert st2.next
    g2.update_state(cfg, values={"human_answer": "approve"})
    g2.invoke(None, cfg)
    st3 = g2.get_state(cfg)
    assert not st3.next
    assert st3.values.get("human_answer") == "approve"
    assert st3.values.get("step") == "b"


def test_h4_resume_lock_conflict(monkeypatch):
    monkeypatch.delenv("CHECKPOINT_BACKEND", raising=False)
    clear_settings_cache()
    with resume_lock("h4"):
        with pytest.raises(ResumeConflictError) as ei:
            with resume_lock("h4"):
                pass
    assert "会话恢复冲突" in ei.value.user_message
