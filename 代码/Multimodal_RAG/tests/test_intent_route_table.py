import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.all_router import route_by_intent
from graph.intent_route_table import INTENT_ROUTE_TABLE
from utils.graph_qa import (
    GraphEvidence,
    GraphQAResult,
    reset_graph_qa_for_tests,
    set_graph_qa_for_tests,
)
from utils.settings import clear_settings_cache


def test_route_table_keys_and_values():
    expected = {
        "chitchat": "chitchat_node",
        "kb_qa": "first_chatbot",
        "image_search": "retriever_node",
        "clarify": "clarify_node",
        "refuse": "refuse_node",
        "web_fallback": "web_fallback",
        "multi_hop": "graph_qa_node",
    }
    assert set(INTENT_ROUTE_TABLE.keys()) == set(expected.keys())
    for k, v in expected.items():
        assert INTENT_ROUTE_TABLE[k] == v


@pytest.fixture(autouse=True)
def _graph_route_clean(monkeypatch):
    monkeypatch.delenv("GRAPHRAG_ENABLED", raising=False)
    clear_settings_cache()
    reset_graph_qa_for_tests()
    yield
    reset_graph_qa_for_tests()
    clear_settings_cache()


class _FakeReady:
    def is_ready(self):
        return True

    def ask(self, question: str):
        return GraphQAResult(
            answer="ok", evidence=[GraphEvidence(id_or_key="E1", snippet="s")]
        )


def test_default_multi_hop_to_kb():
    st = {"intent": "multi_hop", "intent_confidence": 0.9}
    assert route_by_intent(st) == "first_chatbot"


def test_enabled_ready_routes_graph(monkeypatch):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "true")
    clear_settings_cache()
    set_graph_qa_for_tests(_FakeReady())
    st = {"intent": "multi_hop", "intent_confidence": 0.9}
    assert route_by_intent(st) == "graph_qa_node"


def test_enabled_not_ready_degrades(monkeypatch, caplog):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "true")
    clear_settings_cache()
    reset_graph_qa_for_tests()
    st = {"intent": "multi_hop", "intent_confidence": 0.9}
    with caplog.at_level("WARNING"):
        assert route_by_intent(st) == "first_chatbot"
    assert any("[graph-degraded] reason=not_ready" in r.message for r in caplog.records)


def test_kb_qa_always_first_chatbot(monkeypatch):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "true")
    clear_settings_cache()
    set_graph_qa_for_tests(_FakeReady())
    st = {"intent": "kb_qa", "intent_confidence": 0.9}
    assert route_by_intent(st) == "first_chatbot"
