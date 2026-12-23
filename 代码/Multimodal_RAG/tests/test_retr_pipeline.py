import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import query_rewrite as qr
from utils.retr_pipeline import retrieve_with_rewrite_rerank
from utils.retriever_rerank import Hit, reset_for_tests, set_reranker_for_tests


@pytest.fixture(autouse=True)
def _reset():
    qr.reset_for_tests()
    reset_for_tests()
    yield
    qr.reset_for_tests()
    reset_for_tests()


def test_rewrite_enabled_passes_rewritten_query():
    seen = []

    def search(q):
        seen.append(q)
        return [Hit("A", "t", 1.0)]

    qr.set_rewriter_for_tests(lambda q: q + "_R")
    retrieve_with_rewrite_rerank(
        "Q", search, rewrite_enabled=True, rerank_enabled=False, top_k=5
    )
    assert seen == ["Q_R"]


def test_rewrite_disabled_keeps_query():
    seen = []

    def search(q):
        seen.append(q)
        return [Hit("A", "t", 1.0)]

    retrieve_with_rewrite_rerank(
        "Q", search, rewrite_enabled=False, rerank_enabled=False, top_k=5
    )
    assert seen == ["Q"]


def test_rerank_and_top_k():
    def search(_q):
        return [Hit("A", "a", 0.1), Hit("B", "b", 0.9), Hit("C", "c", 0.5)]

    out = retrieve_with_rewrite_rerank(
        "q", search, rewrite_enabled=False, rerank_enabled=True, top_k=2
    )
    assert [h.doc_id for h in out] == ["B", "C"]
