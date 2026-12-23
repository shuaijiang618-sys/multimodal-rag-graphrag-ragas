import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MAIN = ROOT / "main.py"


def test_save_to_knowledge_wires_submit_and_jail():
    src = MAIN.read_text(encoding="utf-8")
    assert "submit_job" in src
    assert "assert_readable_path" in src
    assert "get_allowed_read_roots" in src
    assert "def get_ingest_job_status" in src
    assert "PathJailError" in src
    tree = ast.parse(src)
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert "get_ingest_job_status" in names
    # save_to_knowledge method exists on ProcessorAPP
    assert "def save_to_knowledge" in src
    assert "job_id=" in src
