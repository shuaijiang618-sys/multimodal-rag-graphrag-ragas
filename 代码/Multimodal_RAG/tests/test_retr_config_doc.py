from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT.parent.parent / "docs" / "CONFIG.md"
ENV_EXAMPLE = ROOT / ".env.example"


def test_config_documents_retr():
    text = CONFIG.read_text(encoding="utf-8")
    for k in (
        "RETR_REWRITE_ENABLED",
        "RETR_RERANK_ENABLED",
        "RETR_TOP_K",
        "GOLDEN_SET_PATH",
    ):
        assert k in text
    assert "[retr-config]" in text
    assert "FakeRetriever" in text or "Fake" in text
    assert "golden_set" in text


def test_env_example_retr():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "RETR_REWRITE_ENABLED" in text
    assert "RETR_RERANK_ENABLED" in text
    assert "RETR_TOP_K" in text
    assert "GOLDEN_SET_PATH" in text
