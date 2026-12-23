from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT.parent.parent / "docs" / "CONFIG.md"
ENV_EXAMPLE = ROOT / ".env.example"


def test_config_dashboard_section():
    text = CONFIG.read_text(encoding="utf-8")
    assert "tokens_in" in text
    assert "tokens_out" in text
    assert "evaluation_score" in text
    assert "quality_below_threshold" in text
    assert "human_review" in text or "human_review" in text.lower()
    assert "0.7" in text
    assert "cost_usd" in text.lower() or "cost_usd" in text
    assert "Fake" in text or "MemoryRecorder" in text or "夹具" in text


def test_env_example_comment():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "成本/质量看板" in text or "tokens_in" in text
