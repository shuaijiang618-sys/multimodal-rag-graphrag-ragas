"""Hard-gate offline golden eval — no live Milvus/LLM (Plan D9)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import ast

_SRC = Path(__file__).read_text(encoding="utf-8")
_tree = ast.parse(_SRC)
_imported = set()
for node in ast.walk(_tree):
    if isinstance(node, ast.Import):
        for alias in node.names:
            _imported.add(alias.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom) and node.module:
        _imported.add(node.module.split(".")[0])
assert "pymilvus" not in _imported
assert "openai" not in _imported

from utils.golden_eval import load_golden_set, run_golden_eval
from utils.retriever_rerank import Hit


class FakeRetriever:
    def __init__(self, mapping: dict[str, list[Hit]]):
        self.mapping = mapping

    def search(self, query: str, *, top_k: int) -> list[Hit]:
        hits = self.mapping.get(query, [])
        return hits[:top_k]


def _full_map() -> dict[str, list[Hit]]:
    cases = load_golden_set()
    m: dict[str, list[Hit]] = {}
    for c in cases:
        eid = c["expected_ids"][0]
        m[c["query"]] = [Hit(doc_id=eid, text=c["query"], score=1.0)]
    return m


def test_golden_set_has_five_cases():
    cases = load_golden_set()
    assert len(cases) >= 5
    for c in cases:
        assert "id" in c and "query" in c and c.get("expected_ids")


def test_golden_eval_all_pass():
    report = run_golden_eval(FakeRetriever(_full_map()))
    assert report.passed
    assert report.total == 5
    assert report.failures == []


def test_golden_eval_failure_locates_case():
    mapping = _full_map()
    # break g3
    cases = load_golden_set()
    q = next(c["query"] for c in cases if c["id"] == "g3")
    mapping[q] = [Hit(doc_id="wrong", text="x", score=1.0)]
    report = run_golden_eval(FakeRetriever(mapping))
    assert report.passed is False
    assert report.failures[0].case_id == "g3"
    assert "sk-" not in str(report)
