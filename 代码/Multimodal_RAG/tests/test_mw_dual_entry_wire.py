from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_dual_entry_has_tenant_and_scoped():
    cli = (ROOT / "graph" / "workflow.py").read_text(encoding="utf-8")
    gr = (ROOT / "graph" / "workflow_gradio.py").read_text(encoding="utf-8")
    for src, name in ((cli, "cli"), (gr, "gradio")):
        assert "tenant_id" in src, name
        assert "scoped_user" in src or "scoped_user_id" in src, name
    assert "tenant_id=" in cli or "tenant_id=tenant_id" in cli
    assert "run_qa_guarded_async" in cli
