"""T10: coexist gates — interrupt / jail / egress / intent route usage."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_qa_graph_keeps_human_approval_interrupt():
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in src
    assert "human_approval" in src
    assert 'route_by_intent' in src


def test_path_jail_and_egress_modules_intact():
    jail = (ROOT / "utils" / "path_jail.py").read_text(encoding="utf-8")
    assert "PathJailError" in jail
    egress = (ROOT / "utils" / "egress_policy.py").read_text(encoding="utf-8")
    assert "assert_egress_allowed" in egress
    assert "EGRESS_DENY_USER_MESSAGE" in egress


def test_entries_do_not_rebuild_stategraph():
    for rel in ("graph/workflow.py", "graph/workflow_gradio.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "StateGraph(" not in src
        assert "from graph.qa_graph import get_qa_graph" in src
