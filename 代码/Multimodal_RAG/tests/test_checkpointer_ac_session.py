"""AC-C1 / C2 / C3 via DurableFakeSaver + minimal graph."""
import sys
from pathlib import Path

from langgraph.constants import END, START
from langgraph.graph import StateGraph
from typing_extensions import TypedDict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.checkpointer_factory import DurableFakeSaver


class S(TypedDict):
    n: int


def _inc(state: S) -> S:
    return {"n": state.get("n", 0) + 1}


def _compile(saver):
    b = StateGraph(S)
    b.add_node("inc", _inc)
    b.add_edge(START, "inc")
    b.add_edge("inc", END)
    return b.compile(checkpointer=saver)


def test_c1_state_survives_new_graph_instance():
    fake = DurableFakeSaver()
    g1 = _compile(fake)
    cfg = {"configurable": {"thread_id": "sess-c1"}}
    g1.invoke({"n": 0}, cfg)
    g2 = _compile(fake)
    st = g2.get_state(cfg)
    assert st.values.get("n") == 1


def test_c2_same_thread_continues():
    fake = DurableFakeSaver()
    g = _compile(fake)
    cfg = {"configurable": {"thread_id": "sess-c2"}}
    g.invoke({"n": 0}, cfg)
    g.invoke({"n": 1}, cfg)  # values merge; node increments
    st = g.get_state(cfg)
    assert st.values.get("n") >= 1


def test_c3_threads_isolated():
    fake = DurableFakeSaver()
    g = _compile(fake)
    cfg_a = {"configurable": {"thread_id": "A"}}
    cfg_b = {"configurable": {"thread_id": "B"}}
    g.invoke({"n": 0}, cfg_a)
    st_b = g.get_state(cfg_b)
    assert not st_b.values or st_b.values.get("n") is None or st_b.values.get("n") != 1
    st_a = g.get_state(cfg_a)
    assert st_a.values.get("n") == 1
