from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT.parent.parent / "docs" / "CONFIG.md"
ENV_EXAMPLE = ROOT / ".env.example"


def test_config_documents_ingest_defaults():
    text = CONFIG.read_text(encoding="utf-8")
    assert "INGEST_MAX_RUNNING" in text
    assert "INGEST_QUEUE_MAX" in text
    assert "INGEST_JOB_TIMEOUT_MS" in text
    assert "`2`" in text or "默认 `2`" in text
    assert "`8`" in text or "默认 `8`" in text
    assert "600000" in text
    assert "[ingest-config]" in text
    assert "save_context" in text


def test_env_example_has_ingest_keys():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "INGEST_MAX_RUNNING" in text
    assert "INGEST_QUEUE_MAX" in text
    assert "INGEST_JOB_TIMEOUT_MS" in text
