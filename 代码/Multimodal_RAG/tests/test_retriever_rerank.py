import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.retriever_rerank import Hit, rerank, reset_for_tests, set_reranker_for_tests


@pytest.fixture(autouse=True)
def _reset():
    reset_for_tests()
    yield
    reset_for_tests()


def test_default_score_order():
    hits = [
        Hit("A", "a", 0.1),
        Hit("B", "b", 0.9),
        Hit("C", "c", 0.5),
    ]
    out = rerank("q", hits)
    assert [h.doc_id for h in out] == ["B", "C", "A"]


def test_fake_puts_b_first():
    def fake(_q, hs):
        b = next(h for h in hs if h.doc_id == "B")
        rest = [h for h in hs if h.doc_id != "B"]
        return [b] + rest

    set_reranker_for_tests(fake)
    hits = [Hit("A", "a", 1.0), Hit("B", "b", 0.1), Hit("C", "c", 0.5)]
    out = rerank("q", hits)
    assert out[0].doc_id == "B"
    assert {h.doc_id for h in out} <= {"A", "B", "C"}


def test_fault_keeps_order(caplog):
    def boom(_q, _h):
        raise RuntimeError("x")

    set_reranker_for_tests(boom)
    hits = [Hit("A", "a", 1.0), Hit("B", "b", 0.1)]
    with caplog.at_level("WARNING"):
        out = rerank("q", hits)
    assert [h.doc_id for h in out] == ["A", "B"]
    assert any("[retr-rerank]" in r.message for r in caplog.records)
