"""T01: capability_registry core (Plan D2–D7, D21)."""

from __future__ import annotations

import logging

import pytest

from utils.capability_registry import (
    RegistryDuplicateError,
    RegistryLookupError,
    llm_registry,
    normalize_id,
    reset_all_for_tests,
    tool_registry,
)


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_all_for_tests()
    yield
    reset_all_for_tests()


def test_normalize_case_insensitive():
    assert normalize_id("LLM.Text") == "llm.text"
    assert normalize_id("  Tool.Web_Search ") == "tool.web_search"


def test_empty_id_fails():
    with pytest.raises(RegistryLookupError):
        normalize_id("   ")


def test_register_resolve_case_variant():
    sentinel = object()
    llm_registry.register("llm.text", lambda: sentinel)
    assert llm_registry.resolve("LLM.TEXT") is sentinel


def test_unknown_id_raises(caplog):
    with caplog.at_level(logging.WARNING):
        with pytest.raises(RegistryLookupError) as ei:
            llm_registry.resolve("llm.nope")
    assert ei.value.logical_id == "llm.nope"
    assert "sk-" not in str(ei.value)
    assert any("unknown_id" in r.message for r in caplog.records)


def test_duplicate_register_rejected(caplog):
    llm_registry.register("llm.text", lambda: 1)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(RegistryDuplicateError):
            llm_registry.register("LLM.Text", lambda: 2)
    assert llm_registry.resolve("llm.text") == 1
    assert any("duplicate_id" in r.message for r in caplog.records)


def test_inject_fake_via_register():
    fake = object()
    tool_registry.register("tool.search_context", lambda: fake)
    assert tool_registry.resolve("tool.search_context") is fake


def test_factory_error_propagates_no_secret_in_log(caplog):
    def boom():
        raise RuntimeError("missing key sk-SECRETKEY123")

    llm_registry.register("llm.text", boom)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(RuntimeError, match="sk-SECRETKEY123"):
            llm_registry.resolve("llm.text")
    for r in caplog.records:
        if "resolve_failed" in r.message:
            assert "sk-SECRETKEY123" not in r.message
