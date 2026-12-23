from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_interrupt_and_jail_and_egress_intent_ingest():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
    assert "human_approval" in qa
    assert "route_by_intent" in qa
    jail = (ROOT / "utils" / "path_jail.py").read_text(encoding="utf-8")
    assert "assert_readable_path" in jail
    sand = (ROOT / "utils" / "tool_sandbox.py").read_text(encoding="utf-8")
    assert "def run_tool" in sand
    entry = (ROOT / "utils" / "qa_entry.py").read_text(encoding="utf-8")
    assert "run_qa_guarded" in entry
    ingest = (ROOT / "utils" / "ingest_jobs.py").read_text(encoding="utf-8")
    assert "submit_job" in ingest
