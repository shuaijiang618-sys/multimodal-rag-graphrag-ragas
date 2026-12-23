"""T08: AC combo — golden set ≥5 + pipeline mounted in search_node."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_golden_set_at_least_five():
    path = ROOT / "eval" / "golden_set.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    assert len(data) >= 5
    for c in data:
        assert c.get("id")
        assert c.get("query")
        assert c.get("expected_ids")


def test_pipeline_mounted_in_search_node():
    src = (ROOT / "graph" / "search_node.py").read_text(encoding="utf-8")
    assert "retrieve_with_rewrite_rerank" in src
