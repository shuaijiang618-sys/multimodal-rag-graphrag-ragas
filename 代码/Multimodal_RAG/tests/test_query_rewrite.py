import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import query_rewrite as qr


@pytest.fixture(autouse=True)
def _reset():
    qr.reset_for_tests()
    yield
    qr.reset_for_tests()


def test_normalize():
    assert qr.rewrite_query("  hello   world  ") == "hello world"


def test_injected_rewriter():
    qr.set_rewriter_for_tests(lambda q: q + "_X")
    assert qr.rewrite_query("ab") == "ab_X"


def test_fault_returns_original(caplog):
    def boom(_):
        raise RuntimeError("fail")

    qr.set_rewriter_for_tests(boom)
    with caplog.at_level("WARNING"):
        assert qr.rewrite_query("keep") == "keep"
    assert any("[retr-rewrite]" in r.message for r in caplog.records)
