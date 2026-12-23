"""T05: evaluate_node LLM via registry (Plan D9c)."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_evaluate_source_uses_llm_registry():
    src = (ROOT / "graph" / "evaluate_node.py").read_text(encoding="utf-8")
    assert 'llm_registry.resolve("llm.text")' in src
    assert "LangchainLLMWrapper(get_llm())" not in src
    assert "from my_llm import get_llm" not in src


def test_get_rag_evaluator_uses_registry(monkeypatch):
    # Stub heavy deps so evaluate_node can import without ragas/pymilvus.
    for name in (
        "ragas",
        "ragas.embeddings",
        "ragas.llms",
        "evaluate",
        "evaluate.evaluate_self",
    ):
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name))

    ragas_emb = sys.modules["ragas.embeddings"]
    ragas_llms = sys.modules["ragas.llms"]
    eval_self = sys.modules["evaluate.evaluate_self"]
    ragas_emb.LangchainEmbeddingsWrapper = MagicMock(side_effect=lambda e: ("emb", e))
    ragas_llms.LangchainLLMWrapper = MagicMock(side_effect=lambda llm: ("llm", llm))

    class _RAGEvaluator:
        def __init__(self, llm, emb):
            self.llm = llm
            self.emb = emb

    eval_self.RAGEvaluator = _RAGEvaluator

    # Fresh import
    sys.modules.pop("graph.evaluate_node", None)
    from utils.capability_registry import llm_registry, reset_all_for_tests

    reset_all_for_tests()
    fake = object()
    llm_registry.register("llm.text", lambda: fake)

    import graph.evaluate_node as en

    monkeypatch.setattr(en, "get_embedding", lambda: object())
    en._rag_evaluator = None
    ev = en.get_rag_evaluator()
    assert ev.llm == ("llm", fake)
    en._rag_evaluator = None
    reset_all_for_tests()
