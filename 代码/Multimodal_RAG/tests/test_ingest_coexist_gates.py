import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_qa_graph_interrupt_intact():
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in src
    assert "human_approval" in src


def test_path_jail_assert_readable_intact():
    jail = (ROOT / "utils" / "path_jail.py").read_text(encoding="utf-8")
    assert "def assert_readable_path" in jail
    assert "PathJailError" in jail


def test_egress_and_intent_not_removed():
    sandbox = (ROOT / "utils" / "tool_sandbox.py").read_text(encoding="utf-8")
    assert "def run_tool" in sandbox
    intent = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "route_by_intent" in intent
