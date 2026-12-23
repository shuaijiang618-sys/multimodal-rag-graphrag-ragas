from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT.parent.parent / "docs" / "CONFIG.md"
ENV_EXAMPLE = ROOT / ".env.example"


def test_config_documents_graphrag():
    text = CONFIG.read_text(encoding="utf-8")
    assert "GRAPHRAG_ENABLED" in text
    assert "false" in text
    assert "[graph-config]" in text
    assert "[graph-degraded]" in text
    assert "Fake" in text or "假" in text or "夹具" in text


def test_env_example_graphrag():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "GRAPHRAG_ENABLED" in text
