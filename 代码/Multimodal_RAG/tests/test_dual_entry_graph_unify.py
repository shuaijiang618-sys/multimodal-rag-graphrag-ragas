"""T08: dual-entry thin adapters share get_qa_graph singleton (Plan D14/D15/D24)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_both_entries_import_get_qa_graph_no_stategraph():
    for rel in ("graph/workflow.py", "graph/workflow_gradio.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "from graph.qa_graph import get_qa_graph" in src
        assert "StateGraph(" not in src
        assert "builder.add_node" not in src
        assert "graph = get_qa_graph()" in src


def test_workflow_modules_share_same_graph_object(monkeypatch):
    import types
    from unittest.mock import MagicMock

    stubs = {
        "ragas": types.ModuleType("ragas"),
        "ragas.embeddings": types.ModuleType("ragas.embeddings"),
        "ragas.llms": types.ModuleType("ragas.llms"),
        "evaluate": types.ModuleType("evaluate"),
        "evaluate.evaluate_self": types.ModuleType("evaluate.evaluate_self"),
        "pymilvus": types.ModuleType("pymilvus"),
        "gradio": types.ModuleType("gradio"),
    }
    stubs["ragas.embeddings"].LangchainEmbeddingsWrapper = MagicMock
    stubs["ragas.llms"].LangchainLLMWrapper = MagicMock
    stubs["evaluate.evaluate_self"].RAGEvaluator = MagicMock
    stubs["pymilvus"].AnnSearchRequest = MagicMock
    stubs["pymilvus"].WeightedRanker = MagicMock
    # minimal gradio surface used at import
    gr = stubs["gradio"]
    gr.Blocks = MagicMock()
    gr.Label = MagicMock()
    gr.Chatbot = MagicMock()
    gr.MultimodalTextbox = MagicMock()
    gr.themes = MagicMock()
    gr.themes.Soft = MagicMock()
    monkeypatch.setitem(sys.modules, "gradio.ChatMessage", MagicMock)
    for k, v in stubs.items():
        monkeypatch.setitem(sys.modules, k, v)
    # ChatMessage import path
    chat_mod = types.ModuleType("gradio")
    chat_mod.ChatMessage = MagicMock
    chat_mod.Blocks = MagicMock(return_value=MagicMock(__enter__=MagicMock(return_value=MagicMock()), __exit__=MagicMock()))
    chat_mod.Label = MagicMock()
    chat_mod.Chatbot = MagicMock()
    chat_mod.MultimodalTextbox = MagicMock()
    themes = types.ModuleType("gradio.themes")
    themes.Soft = MagicMock()
    chat_mod.themes = themes
    monkeypatch.setitem(sys.modules, "gradio", chat_mod)

    import graph.qa_graph as qg

    qg.reset_qa_graph_for_tests()
    sentinel = object()
    monkeypatch.setattr(qg, "build_qa_graph", lambda: sentinel)

    # Force re-import adapters after stubbing
    for mod in ("graph.workflow", "graph.workflow_gradio", "graph.evaluate_node", "graph.tools", "graph.search_node"):
        sys.modules.pop(mod, None)

    import graph.workflow as wf
    import graph.workflow_gradio as wfg

    assert wf.graph is wfg.graph is sentinel
    qg.reset_qa_graph_for_tests()
