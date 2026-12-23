"""T08: coexist gates — do not weaken Jail/Filter/CHK/Intent/rate/egress/registry/worker/tenant."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_interrupt_and_human_approval_intact():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
    assert "human_approval" in qa


def test_path_jail_intact():
    jail = (ROOT / "utils" / "path_jail.py").read_text(encoding="utf-8")
    assert "assert_readable_path" in jail


def test_admit_intact():
    entry = (ROOT / "utils" / "qa_entry.py").read_text(encoding="utf-8")
    assert "admit_or_reject" in entry


def test_egress_run_tool_intact():
    sand = (ROOT / "utils" / "tool_sandbox.py").read_text(encoding="utf-8")
    assert "def run_tool" in sand


def test_ingest_submit_job_intact():
    ingest = (ROOT / "utils" / "ingest_jobs.py").read_text(encoding="utf-8")
    assert "submit_job" in ingest


def test_tenant_middleware_intact():
    settings = (ROOT / "utils" / "settings.py").read_text(encoding="utf-8")
    assert "MW_TENANT_REQUIRED" in settings
    mw = (ROOT / "utils" / "qa_middleware.py").read_text(encoding="utf-8")
    assert "tenant" in mw.lower()


def test_eval_threshold_and_route_human_intact():
    router = (ROOT / "graph" / "all_router.py").read_text(encoding="utf-8")
    assert "0.7" in router
    assert "route_human_node" in router
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "route_human_node" in qa
