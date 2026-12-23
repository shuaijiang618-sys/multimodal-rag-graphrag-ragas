import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.all_router import route_by_intent
from utils.citations import citations_from_graph_evidence, citations_from_vector_docs
from utils.graph_qa import (
    GraphEvidence,
    GraphQAResult,
    reset_graph_qa_for_tests,
    set_graph_qa_for_tests,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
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
            answer="a", evidence=[GraphEvidence(id_or_key="E1", snippet="s")]
        )


def test_default_multi_hop_kb():
    assert (
        route_by_intent({"intent": "multi_hop", "intent_confidence": 0.9})
        == "first_chatbot"
    )


def test_enabled_ready_graph(monkeypatch):
    monkeypatch.setenv("GRAPHRAG_ENABLED", "true")
    clear_settings_cache()
    set_graph_qa_for_tests(_FakeReady())
    assert (
        route_by_intent({"intent": "multi_hop", "intent_confidence": 0.9})
        == "graph_qa_node"
    )


def test_citations_distinguish():
    v = citations_from_vector_docs([{"filename": "a", "text": "t"}])
    g = citations_from_graph_evidence([{"id_or_key": "E", "snippet": "s"}])
    assert v[0].source_type == "vector"
    assert g[0].source_type == "graph"
