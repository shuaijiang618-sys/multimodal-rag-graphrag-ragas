import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_SRC = (ROOT / "utils" / "langfuse_tracing.py").read_text(encoding="utf-8")
assert "client.score" not in _SRC

from utils.langfuse_tracing import (
    MemoryRecorder,
    NoOpTracer,
    extract_token_usage,
    record_human_feedback,
    start_qa_trace,
    end_qa_trace,
)


def test_extract_usage_metadata():
    msg = SimpleNamespace(usage_metadata={"input_tokens": 3, "output_tokens": 5})
    assert extract_token_usage(msg) == (3, 5)


def test_extract_token_usage_path2():
    msg = SimpleNamespace(
        response_metadata={
            "token_usage": {"prompt_tokens": 10, "completion_tokens": 20}
        }
    )
    assert extract_token_usage(msg) == (10, 20)


def test_extract_usage_block():
    msg = SimpleNamespace(
        response_metadata={"usage": {"prompt_tokens": 1, "completion_tokens": 2}}
    )
    assert extract_token_usage(msg) == (1, 2)


def test_extract_none():
    assert extract_token_usage(SimpleNamespace()) is None
    assert extract_token_usage(None) is None


def test_record_human_feedback():
    rec = MemoryRecorder()
    t = NoOpTracer(recorder=rec)
    start_qa_trace(t)
    try:
        record_human_feedback("Approve")
        assert rec.feedbacks
        assert rec.feedbacks[-1]["decision"] == "approve"
        assert rec.feedbacks[-1]["name"] == "human_review"
        assert rec.feedbacks[-1]["trace_id"]
    finally:
        end_qa_trace(t)


def test_record_feedback_no_active_ok():
    record_human_feedback("rejected")


def test_record_feedback_append_error(monkeypatch):
    rec = MemoryRecorder()

    class BoomList(list):
        def append(self, item):
            raise RuntimeError("boom")

    rec.feedbacks = BoomList()
    t = NoOpTracer(recorder=rec)
    start_qa_trace(t)
    try:
        record_human_feedback("approve")  # must not raise
    finally:
        end_qa_trace(t)
