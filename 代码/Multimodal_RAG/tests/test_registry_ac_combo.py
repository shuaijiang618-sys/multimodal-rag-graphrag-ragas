"""T10: AC-C2 / tool.web_search → my_search run_tool gates."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_unknown_id_message_has_no_secret():
    from utils.capability_registry import RegistryLookupError, llm_registry, reset_all_for_tests

    reset_all_for_tests()
    with pytest.raises(RegistryLookupError) as ei:
        llm_registry.resolve("llm.totally_unknown")
    assert "sk-" not in str(ei.value)
    reset_all_for_tests()


def test_missing_config_resolve_failed_log_no_secret(caplog, monkeypatch):
    from utils.capability_registry import llm_registry, reset_all_for_tests
    from utils.settings import ConfigMissingError, clear_settings_cache

    reset_all_for_tests()
    for k in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    with caplog.at_level(logging.WARNING):
        with pytest.raises(ConfigMissingError) as ei:
            llm_registry.resolve("llm.text")
    assert "sk-" not in str(ei.value)
    for r in caplog.records:
        if "resolve_failed" in r.message:
            assert "sk-" not in r.message
    reset_all_for_tests()


def test_web_search_tool_source_still_uses_run_tool():
    src = (ROOT / "graph" / "tools.py").read_text(encoding="utf-8")
    assert "run_tool" in src
    assert "from utils.tool_sandbox import run_tool" in src
    reg = (ROOT / "utils" / "capability_registry.py").read_text(encoding="utf-8")
    assert "from graph.tools import my_search" in reg
