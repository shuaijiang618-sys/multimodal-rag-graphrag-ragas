import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
_imported = set()
for node in ast.walk(_tree):
    if isinstance(node, ast.Import):
        for a in node.names:
            _imported.add(a.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom) and node.module:
        _imported.add(node.module.split(".")[0])
assert "langfuse" not in _imported

from utils.langfuse_tracing import (
    MemoryRecorder,
    NoOpTracer,
    extract_token_usage,
    record_human_feedback,
    start_qa_trace,
    end_qa_trace,
)


def test_combo_usage_and_feedback_and_docs():
    assert extract_token_usage(
        SimpleNamespace(
            response_metadata={
                "token_usage": {"prompt_tokens": 2, "completion_tokens": 3}
            }
        )
    ) == (2, 3)
    rec = MemoryRecorder()
    t = NoOpTracer(recorder=rec)
    start_qa_trace(t)
    try:
        record_human_feedback("rejected")
        assert rec.feedbacks[-1]["decision"] == "rejected"
    finally:
        end_qa_trace(t)
    ev = (ROOT / "graph" / "evaluate_node.py").read_text(encoding="utf-8")
    assert "quality_below_threshold" in ev
    cfg = (ROOT.parent.parent / "docs" / "CONFIG.md").read_text(encoding="utf-8")
    assert "tokens_in" in cfg and "human_review" in cfg
