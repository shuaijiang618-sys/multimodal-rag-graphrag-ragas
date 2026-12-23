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

from utils.graph_qa import (
    GraphEvidence,
    GraphQAResult,
    NullGraphQA,
    get_graph_qa,
    reset_graph_qa_for_tests,
    set_graph_qa_for_tests,
)


@pytest.fixture(autouse=True)
def _reset():
    reset_graph_qa_for_tests()
    yield
    reset_graph_qa_for_tests()


def test_null_not_ready_and_ask_raises():
    port = NullGraphQA()
    assert port.is_ready() is False
    with pytest.raises(RuntimeError, match="graph_qa_not_ready"):
        port.ask("q")
    assert get_graph_qa().is_ready() is False


def test_inject_fake():
    class Fake:
        def is_ready(self):
            return True

        def ask(self, question: str):
            return GraphQAResult(
                answer=f"A:{question}",
                evidence=[GraphEvidence(id_or_key="E1", snippet="s")],
            )

    set_graph_qa_for_tests(Fake())
    g = get_graph_qa()
    assert g.is_ready() is True
    r = g.ask("hello")
    assert r.answer == "A:hello"
    assert r.evidence[0].id_or_key == "E1"
