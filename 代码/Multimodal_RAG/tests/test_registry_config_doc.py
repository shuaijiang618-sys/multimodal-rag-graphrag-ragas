"""T09: CONFIG documents default registry logical IDs (Plan D19)."""

from __future__ import annotations

from pathlib import Path


def _config_path() -> Path:
    # tests/ -> Multimodal_RAG -> 代码 -> 资料根
    repo = Path(__file__).resolve().parents[3]
    cand = repo / "docs" / "CONFIG.md"
    if cand.is_file():
        return cand
    raise FileNotFoundError(cand)


def test_config_lists_default_logical_ids():
    text = _config_path().read_text(encoding="utf-8")
    for lid in (
        "llm.text",
        "llm.multimodal",
        "tool.search_context",
        "tool.web_search",
        "retriever.kb_default",
    ):
        assert lid in text
    assert "Capability Registry" in text
    assert "无" in text and "REGISTRY_*" in text
