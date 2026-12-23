"""AC-F5: knowledge-base hybrid_search must not force user == filter."""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RETRIEVER = ROOT / "milvus_db" / "db_retriever.py"


def test_hybrid_search_has_no_user_filter():
    src = RETRIEVER.read_text(encoding="utf-8")
    assert "build_user_eq_filter" not in src
    assert 'filter_expr = None' in src
    assert "user ==" not in src


def test_no_user_eq_string_constants():
    tree = ast.parse(RETRIEVER.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            assert "user ==" not in node.value
