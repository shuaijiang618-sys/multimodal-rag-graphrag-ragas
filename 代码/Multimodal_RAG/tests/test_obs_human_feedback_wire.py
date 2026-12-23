import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_human_approval_source_gates():
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    assert "record_human_feedback" in src
    assert 'wrap_node("human_approval"' not in src


def test_human_approval_records_feedback(monkeypatch):
    # Stub heavy deps so importing qa_graph does not require ragas/etc.
    if "ragas" not in sys.modules:
        ragas = types.ModuleType("ragas")
        emb = types.ModuleType("ragas.embeddings")
        llms = types.ModuleType("ragas.llms")

        class _W:
            def __init__(self, *a, **k):
                pass

        emb.LangchainEmbeddingsWrapper = _W
        llms.LangchainLLMWrapper = _W
        sys.modules["ragas"] = ragas
        sys.modules["ragas.embeddings"] = emb
        sys.modules["ragas.llms"] = llms

    # Ensure evaluate_node can import without real RAGEvaluator
    eval_mod = types.ModuleType("evaluate.evaluate_self")

    class RAGEvaluator:
        def __init__(self, *a, **k):
            pass

    eval_mod.RAGEvaluator = RAGEvaluator
    sys.modules.setdefault("evaluate", types.ModuleType("evaluate"))
    sys.modules["evaluate.evaluate_self"] = eval_mod

    from graph.qa_graph import human_approval
    from utils.langfuse_tracing import (
        MemoryRecorder,
        NoOpTracer,
        end_qa_trace,
        start_qa_trace,
    )

    rec = MemoryRecorder()
    t = NoOpTracer(recorder=rec)
    start_qa_trace(t)
    try:
        human_approval({"human_answer": "approve"})
        assert any(f.get("decision") == "approve" for f in rec.feedbacks)
    finally:
        end_qa_trace(t)
