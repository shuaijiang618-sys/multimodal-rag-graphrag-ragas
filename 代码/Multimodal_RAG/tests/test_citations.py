import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.citations import (
    Citation,
    citations_from_graph_evidence,
    citations_from_vector_docs,
    merge_citations,
)


def test_vector_and_graph_fields():
    v = citations_from_vector_docs(
        [{"filename": "a.pdf", "text": "hello world"}, {"text": "x"}]
    )
    assert v[0].source_type == "vector"
    assert v[0].id_or_key == "a.pdf"
    assert v[0].snippet == "hello world"
    assert v[1].id_or_key == "vector_anon_1"

    g = citations_from_graph_evidence(
        [{"id_or_key": "E1", "snippet": "rel"}, {"id_or_key": "", "snippet": "skip"}]
    )
    assert len(g) == 1
    assert g[0].source_type == "graph"
    assert g[0].id_or_key == "E1"


def test_snippet_truncate():
    long = "x" * 250
    v = citations_from_vector_docs([{"filename": "f", "text": long}])
    assert len(v[0].snippet) == 200


def test_merge_dedupe_preserve_order():
    a = [Citation("vector", "1", "a"), Citation("graph", "1", "g")]
    b = [Citation("vector", "1", "dup"), Citation("vector", "2", "b")]
    m = merge_citations(a, b)
    assert [(c.source_type, c.id_or_key) for c in m] == [
        ("vector", "1"),
        ("graph", "1"),
        ("vector", "2"),
    ]
