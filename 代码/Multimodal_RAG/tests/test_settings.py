import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import (
    PROJECT_ROOT,
    ConfigMissingError,
    clear_settings_cache,
    get_settings,
    require_embedding_keys,
    require_llm_keys,
    require_milvus,
    require_paths,
    require_search_keys,
    safe_error_message,
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    keys = [
        "LLM_PROVIDER",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "ENABLE_MULTIMODAL",
        "ALIBABA_API_KEY",
        "ALIBABA_BASE_URL",
        "ENABLE_WEB_SEARCH",
        "ZHIPU_API_KEY",
        "MILVUS_URI",
        "MILVUS_USER",
        "MILVUS_PASSWORD",
        "MILVUS_DB_NAME",
        "RAG_OUTPUT_DIR",
        "RAG_IMAGES_DIR",
    ]
    for k in keys:
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_strip_whitespace(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "  sk-test  ")
    monkeypatch.setenv("OPENAI_BASE_URL", " https://example.com/v1 ")
    clear_settings_cache()
    s = get_settings()
    assert s.openai_api_key == "sk-test"
    assert s.openai_base_url == "https://example.com/v1"


def test_require_llm_missing(monkeypatch):
    clear_settings_cache()
    with pytest.raises(ConfigMissingError) as ei:
        require_llm_keys()
    assert "OPENAI_API_KEY" in ei.value.names
    assert "OPENAI_BASE_URL" in ei.value.names


def test_require_llm_ok(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.example/v1")
    clear_settings_cache()
    s = require_llm_keys()
    assert s.openai_api_key == "sk"


def test_require_embedding_respects_switch(monkeypatch):
    monkeypatch.setenv("ENABLE_MULTIMODAL", "false")
    clear_settings_cache()
    with pytest.raises(ConfigMissingError):
        require_embedding_keys()


def test_require_embedding_needs_keys(monkeypatch):
    monkeypatch.setenv("ENABLE_MULTIMODAL", "true")
    clear_settings_cache()
    with pytest.raises(ConfigMissingError) as ei:
        require_embedding_keys()
    assert "ALIBABA_API_KEY" in ei.value.names


def test_require_search_off_by_default(monkeypatch):
    clear_settings_cache()
    with pytest.raises(ConfigMissingError):
        require_search_keys()


def test_require_search_needs_zhipu(monkeypatch):
    monkeypatch.setenv("ENABLE_WEB_SEARCH", "true")
    clear_settings_cache()
    with pytest.raises(ConfigMissingError) as ei:
        require_search_keys()
    assert "ZHIPU_API_KEY" in ei.value.names


def test_require_milvus(monkeypatch):
    clear_settings_cache()
    with pytest.raises(ConfigMissingError) as ei:
        require_milvus()
    assert set(ei.value.names) >= {"MILVUS_URI", "MILVUS_USER", "MILVUS_PASSWORD"}


def test_require_paths_and_resolve(monkeypatch):
    monkeypatch.setenv("RAG_OUTPUT_DIR", "output")
    monkeypatch.setenv("RAG_IMAGES_DIR", "output/images")
    clear_settings_cache()
    s = require_paths()
    assert s.rag_output_path == (PROJECT_ROOT / "output").resolve()
    assert s.rag_images_path == (PROJECT_ROOT / "output" / "images").resolve()


def test_safe_error_message_redacts_key():
    msg = safe_error_message(Exception("failed api_key=sk-secret-should-not-leak unauthorized"))
    assert "sk-secret-should-not-leak" not in msg
    assert "上游认证失败" in msg or "REDACTED" in msg
