"""T07: workflow.py thin adapter gates (Plan D13)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_workflow_no_stategraph_uses_get_qa_graph():
    src = (ROOT / "graph" / "workflow.py").read_text(encoding="utf-8")
    assert "StateGraph(" not in src
    assert "builder.add_node" not in src
    assert "from graph.qa_graph import get_qa_graph" in src
    assert "graph = get_qa_graph()" in src
    assert "execute_graph" in src
