"""T03: search_node retriever via registry (Plan D9b)."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_search_node_source_uses_registry():
    src = (ROOT / "graph" / "search_node.py").read_text(encoding="utf-8")
    assert "retriever_registry.resolve" in src
    assert 'resolve("retriever.kb_default")' in src
    assert "MilvusRetriever(COLLECTION_NAME" not in src


def test_get_retriever_returns_registry_fake(monkeypatch):
    from utils.capability_registry import reset_all_for_tests, retriever_registry

    reset_all_for_tests()
    fake = MagicMock(name="retriever")
    retriever_registry.register("retriever.kb_default", lambda: fake)

    from graph import search_node

    assert search_node._get_retriever() is fake
    reset_all_for_tests()
