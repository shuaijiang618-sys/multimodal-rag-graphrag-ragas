"""T06: qa_graph metadata / singleton (Plan D12, D16, D24, D25)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIRED_NODES = (
    "search_context",
    "web_search_node",
    "human_approval",
    "intent_node",
    "first_chatbot",
    "evaluate_node",
)


def test_qa_graph_source_has_required_nodes_and_interrupt():
    src = (ROOT / "graph" / "qa_graph.py").read_text(encoding="utf-8")
    for name in REQUIRED_NODES:
        assert f'"{name}"' in src or f"'{name}'" in src
    assert "interrupt_before" in src
    assert "human_approval" in src
    assert "tool_registry.resolve" in src
    assert "llm_registry.resolve" in src
    assert "def build_qa_graph" in src
    assert "def get_qa_graph" in src
    assert 'resolve("tool.search_context")' in src
    assert 'resolve("tool.web_search")' in src


def test_get_qa_graph_singleton(monkeypatch):
    import types
    from unittest.mock import MagicMock

    # Stub heavy transitive imports (ragas / pymilvus) for meta singleton test only.
    stubs = {
        "ragas": types.ModuleType("ragas"),
        "ragas.embeddings": types.ModuleType("ragas.embeddings"),
        "ragas.llms": types.ModuleType("ragas.llms"),
        "evaluate": types.ModuleType("evaluate"),
        "evaluate.evaluate_self": types.ModuleType("evaluate.evaluate_self"),
        "pymilvus": types.ModuleType("pymilvus"),
    }
    stubs["ragas.embeddings"].LangchainEmbeddingsWrapper = MagicMock
    stubs["ragas.llms"].LangchainLLMWrapper = MagicMock
    stubs["evaluate.evaluate_self"].RAGEvaluator = MagicMock
    stubs["pymilvus"].AnnSearchRequest = MagicMock
    stubs["pymilvus"].WeightedRanker = MagicMock
    for k, v in stubs.items():
        monkeypatch.setitem(sys.modules, k, v)

    sys.modules.pop("graph.evaluate_node", None)
    sys.modules.pop("graph.tools", None)
    sys.modules.pop("graph.qa_graph", None)
    sys.modules.pop("graph.search_node", None)

    import graph.qa_graph as qg

    qg.reset_qa_graph_for_tests()
    sentinel = object()
    calls = {"n": 0}

    def _fake_build():
        calls["n"] += 1
        return sentinel

    monkeypatch.setattr(qg, "build_qa_graph", _fake_build)
    a = qg.get_qa_graph()
    b = qg.get_qa_graph()
    assert a is b is sentinel
    assert calls["n"] == 1
    qg.reset_qa_graph_for_tests()
