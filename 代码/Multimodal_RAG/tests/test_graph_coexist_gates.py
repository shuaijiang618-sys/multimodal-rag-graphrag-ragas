from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_interrupt_human_approval():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
    assert "human_approval" in qa


def test_path_jail():
    assert "assert_readable_path" in (ROOT / "utils" / "path_jail.py").read_text(
        encoding="utf-8"
    )


def test_admit():
    assert "admit_or_reject" in (ROOT / "utils" / "qa_entry.py").read_text(
        encoding="utf-8"
    )


def test_egress_run_tool():
    assert "def run_tool" in (ROOT / "utils" / "tool_sandbox.py").read_text(
        encoding="utf-8"
    )


def test_ingest_submit_job():
    assert "submit_job" in (ROOT / "utils" / "ingest_jobs.py").read_text(
        encoding="utf-8"
    )


def test_tenant_and_eval_threshold():
    assert "MW_TENANT_REQUIRED" in (ROOT / "utils" / "settings.py").read_text(
        encoding="utf-8"
    )
    assert "0.7" in (ROOT / "graph" / "all_router.py").read_text(encoding="utf-8")


def test_retr_and_golden_intact():
    assert "retrieve_with_rewrite_rerank" in (
        ROOT / "utils" / "retr_pipeline.py"
    ).read_text(encoding="utf-8")
    assert (ROOT / "eval" / "golden_set.json").is_file()
