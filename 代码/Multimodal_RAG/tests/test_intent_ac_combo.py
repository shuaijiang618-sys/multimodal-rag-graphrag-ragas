"""Combo AC coverage for intent routing (Plan §6 / Spec I/R/P)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage
from langgraph.constants import END, START
from langgraph.graph import StateGraph

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.all_router import route_by_intent
from graph.intent_node import FakeIntentClassifier, IntentResult, intent_node, set_intent_classifier
from graph.intent_reply_nodes import (
    CHITCHAT_TEXT,
    REFUSE_TEXT,
    chitchat_node,
    clarify_node,
    refuse_node,
    web_disabled_node,
)
from graph.intent_route_table import INTENT_ROUTE_TABLE
from graph.my_state import MultiModalRAGState
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("INTENT_CONFIDENCE_THRESHOLD", "ENABLE_WEB_SEARCH"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    set_intent_classifier(None)
    yield
    set_intent_classifier(None)
    clear_settings_cache()


def test_i1_i2_state_after_fake():
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="kb_qa", confidence=0.91, slots={"k": 1}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "Flink watermark?"})
    assert out["intent"] == "kb_qa"
    assert out["intent_confidence"] == 0.91
    assert out["intent_slots"]["k"] == 1


def test_i3_low_confidence_clarify(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="kb_qa", confidence=0.5, slots={}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "kb_qa"
    assert out["intent_routed"] == "clarify"
    assert route_by_intent(out) == "clarify_node"


def test_r1_chitchat_short_path_message():
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="chitchat", confidence=0.95, slots={}))
    )
    st = intent_node({"input_type": "has_text", "input_text": "你好"})
    assert route_by_intent(st) == "chitchat_node"
    reply = chitchat_node(st)
    assert reply["final_response"] == CHITCHAT_TEXT


def test_r2_kb_qa_to_first_chatbot():
    st = {"intent": "kb_qa", "intent_confidence": 0.9}
    assert route_by_intent(st) == "first_chatbot"
    assert INTENT_ROUTE_TABLE["kb_qa"] == "first_chatbot"


def test_r3_clarify_question_mark():
    out = clarify_node({"intent_slots": {}})
    assert out["final_response"].endswith("？")


def test_r4_refuse_no_retrieval_text():
    out = refuse_node({})
    assert out["final_response"] == REFUSE_TEXT


def test_r5_web_disabled_and_enabled(monkeypatch):
    monkeypatch.setenv("ENABLE_WEB_SEARCH", "false")
    clear_settings_cache()
    st = {"intent": "web_fallback", "intent_confidence": 0.9}
    assert route_by_intent(st) == "web_disabled_node"
    assert "联网未启用" in web_disabled_node(st)["final_response"]

    monkeypatch.setenv("ENABLE_WEB_SEARCH", "true")
    clear_settings_cache()
    assert route_by_intent(st) == "fourth_chatbot"


def test_r6_only_image_to_retriever():
    out = intent_node({"input_type": "only_image", "input_image": "x"})
    assert out["intent"] == "image_search"
    assert route_by_intent(out) == "retriever_node"


def test_r8_multi_hop_normalize():
    st = {"intent": "multi_hop", "intent_confidence": 0.9}
    assert route_by_intent(st) == "first_chatbot"


def test_p1_degraded(caplog):
    set_intent_classifier(FakeIntentClassifier(error=RuntimeError("x")))
    with caplog.at_level(logging.WARNING):
        out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "clarify"
    assert any("[intent-degraded]" in r.message for r in caplog.records)


def test_p2_unknown_intent():
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="unknown_xyz", confidence=0.99, slots={}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "clarify"
    assert route_by_intent(out) == "clarify_node"


def test_mini_graph_short_path_end():
    """Minimal StateGraph: intent → route → chitchat → END."""
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="chitchat", confidence=0.99, slots={}))
    )

    def _process(state):
        return {
            "input_type": "has_text",
            "input_text": "hi",
            "messages": state.get("messages", []),
        }

    g = StateGraph(MultiModalRAGState)
    g.add_node("process_input", _process)
    g.add_node("intent_node", intent_node)
    g.add_node("chitchat_node", chitchat_node)
    g.add_node("clarify_node", clarify_node)
    g.add_edge(START, "process_input")
    g.add_edge("process_input", "intent_node")
    g.add_conditional_edges(
        "intent_node",
        route_by_intent,
        {"chitchat_node": "chitchat_node", "clarify_node": "clarify_node"},
    )
    g.add_edge("chitchat_node", END)
    g.add_edge("clarify_node", END)
    app = g.compile()
    result = app.invoke(
        {"messages": [HumanMessage(content="你好")]},
        config={"configurable": {}},
    )
    assert any(
        getattr(m, "content", None) == CHITCHAT_TEXT for m in result.get("messages", [])
    )
