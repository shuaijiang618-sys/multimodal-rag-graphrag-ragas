import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_interrupt_human_and_threshold():
    qa = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "interrupt_before" in qa
    assert "human_approval" in qa
    assert "0.7" in (ROOT / "graph" / "all_router.py").read_text(encoding="utf-8")


def test_jail_admit_egress_golden_graphrag():
    assert "assert_readable_path" in (ROOT / "utils" / "path_jail.py").read_text(
        encoding="utf-8"
    )
    assert "admit_or_reject" in (ROOT / "utils" / "qa_entry.py").read_text(
        encoding="utf-8"
    )
    assert "def run_tool" in (ROOT / "utils" / "tool_sandbox.py").read_text(
        encoding="utf-8"
    )
    assert (ROOT / "eval" / "golden_set.json").is_file()
    from utils.settings import clear_settings_cache, get_settings
    import os

    os.environ.pop("GRAPHRAG_ENABLED", None)
    clear_settings_cache()
    assert get_settings().graphrag_enabled is False
    clear_settings_cache()


def _imported_top(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


def test_this_file_no_langfuse_sdk_import():
    assert "langfuse" not in _imported_top(Path(__file__))
