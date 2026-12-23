import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.long_term_memory import build_context_time_filter, combine_user_and_ttl_filter


def test_ttl_expr_shape():
    expr = build_context_time_filter(2_000_000, 10)
    assert "timestamp >=" in expr
    cutoff_part = expr.split(">=")[1].strip()
    assert cutoff_part.lstrip("-").isdigit()


def test_combine_keeps_user_and_ttl():
    expr = combine_user_and_ttl_filter("bob", 5_000_000, 60)
    assert 'user == "bob"' in expr
    assert "timestamp >=" in expr
    assert " and " in expr


def test_search_context_source_wires_ttl():
    text = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "combine_user_and_ttl_filter" in text
    assert "ctx_memory_ttl_seconds" in text
