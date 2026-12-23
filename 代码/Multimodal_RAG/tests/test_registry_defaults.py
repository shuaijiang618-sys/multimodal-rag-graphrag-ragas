"""T02: ensure_defaults + default logical IDs (Plan D1, D8, D10, D11, D20)."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from utils.capability_registry import (
    llm_registry,
    reset_all_for_tests,
    retriever_registry,
    tool_registry,
)
from utils.settings import ConfigMissingError, clear_settings_cache

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    reset_all_for_tests()
    clear_settings_cache()
    yield
    reset_all_for_tests()
    clear_settings_cache()


def test_resolve_llm_text_fake(monkeypatch):
    fake = MagicMock(name="text_llm")
    import my_llm

    monkeypatch.setattr(my_llm, "get_llm", lambda: fake)
    assert llm_registry.resolve("llm.text") is fake


def test_resolve_llm_multimodal_fake(monkeypatch):
    fake = MagicMock(name="mm_llm")
    import my_llm

    monkeypatch.setattr(my_llm, "get_multimodal_llm", lambda: fake)
    assert llm_registry.resolve("llm.multimodal") is fake


def test_resolve_tools_are_graph_tools(monkeypatch):
    """Avoid importing real graph.tools (pymilvus); stub module proves factory wiring."""
    fake_ctx = object()
    fake_web = object()
    if "graph" not in sys.modules:
        graph_pkg = types.ModuleType("graph")
        graph_pkg.__path__ = []  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "graph", graph_pkg)
    tools_mod = types.ModuleType("graph.tools")
    tools_mod.search_context = fake_ctx
    tools_mod.my_search = fake_web
    monkeypatch.setitem(sys.modules, "graph.tools", tools_mod)
    reset_all_for_tests()
    assert tool_registry.resolve("tool.search_context") is fake_ctx
    assert tool_registry.resolve("tool.web_search") is fake_web
    src = (ROOT / "utils" / "capability_registry.py").read_text(encoding="utf-8")
    assert "from graph.tools import search_context" in src
    assert "from graph.tools import my_search" in src


def test_resolve_retriever_inject():
    fake = object()
    reset_all_for_tests()
    retriever_registry.register("retriever.kb_default", lambda: fake)
    assert retriever_registry.resolve("retriever.kb_default") is fake


def test_inject_overrides_default_llm():
    fake = object()
    reset_all_for_tests()
    llm_registry.register("llm.text", lambda: fake)
    assert llm_registry.resolve("llm.text") is fake


def test_multimodal_disabled_raises(monkeypatch):
    monkeypatch.setenv("ENABLE_MULTIMODAL", "false")
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    with pytest.raises(ConfigMissingError) as ei:
        llm_registry.resolve("llm.multimodal")
    assert "sk-" not in str(ei.value)


def test_missing_llm_keys_no_secret_echo(monkeypatch):
    for k in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    with pytest.raises(ConfigMissingError) as ei:
        llm_registry.resolve("llm.text")
    assert "sk-" not in str(ei.value)
