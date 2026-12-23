import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SRC = Path(__file__).read_text(encoding="utf-8")
_tree = ast.parse(_SRC)
_imported = set()
for node in ast.walk(_tree):
    if isinstance(node, ast.Import):
        for alias in node.names:
            _imported.add(alias.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom) and node.module:
        _imported.add(node.module.split(".")[0])
assert "neo4j" not in _imported

from graph.graph_qa_node import graph_answer_node, graph_qa_node, route_after_graph_qa
from utils.graph_qa import (
    GraphEvidence,
    GraphQAResult,
    reset_graph_qa_for_tests,
    set_graph_qa_for_tests,
)


@pytest.fixture(autouse=True)
def _reset():
    reset_graph_qa_for_tests()
    yield
    reset_graph_qa_for_tests()


class _FakeOk:
    def is_ready(self):
        return True

    def ask(self, question: str):
        return GraphQAResult(
            answer=f"ans:{question}",
            evidence=[GraphEvidence(id_or_key="E1", snippet="path")],
        )


class _FakeBoom:
    def is_ready(self):
        return True

    def ask(self, question: str):
        raise RuntimeError("boom")


def test_graph_qa_success_citations():
    set_graph_qa_for_tests(_FakeOk())
    out = graph_qa_node({"input_text": "q"})
    assert out["graph_degraded"] is False
    assert out["graph_answer"] == "ans:q"
    assert out["citations"][0]["source_type"] == "graph"
    assert out["citations"][0]["id_or_key"] == "E1"
    assert route_after_graph_qa(out) == "graph_answer_node"


def test_graph_qa_ask_failed(caplog):
    set_graph_qa_for_tests(_FakeBoom())
    with caplog.at_level("WARNING"):
        out = graph_qa_node({"input_text": "q"})
    assert out["graph_degraded"] is True
    assert any("[graph-degraded] reason=ask_failed" in r.message for r in caplog.records)
    assert route_after_graph_qa(out) == "first_chatbot"


def test_graph_answer_node_writeback():
    state = {
        "graph_answer": "hello",
        "citations": [
            {"source_type": "graph", "id_or_key": "E1", "snippet": "s"}
        ],
    }
    out = graph_answer_node(state)
    assert out["final_response"] == "hello"
    assert out["messages"][0].content == "hello"
    assert out["citations"][0]["source_type"] == "graph"
    assert out["context_retrieved"][0]["category"] == "graph"
    assert out["context_retrieved"][0]["filename"] == "E1"
