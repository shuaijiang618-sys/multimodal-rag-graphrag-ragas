"""T06: retriever_node mounts retrieve_with_rewrite_rerank (Plan D18)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_search_node_mounts_pipeline():
    src = (ROOT / "graph" / "search_node.py").read_text(encoding="utf-8")
    assert "retrieve_with_rewrite_rerank" in src
    assert "retr_top_k" in src or "RETR_TOP_K" in src
    assert "dense_search" in src
    assert "hybrid_search" in src
    # D24: search_context path not forced through pipeline in this file's ToolNode
    assert "SearchContextToolNode" in src


def test_search_context_not_rewired_in_tools():
    tools = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "retrieve_with_rewrite_rerank" not in tools
