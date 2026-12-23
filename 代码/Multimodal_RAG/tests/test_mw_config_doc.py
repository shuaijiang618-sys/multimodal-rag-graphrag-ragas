from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT.parent.parent / "docs" / "CONFIG.md"
ENV_EXAMPLE = ROOT / ".env.example"


def test_config_documents_mw():
    text = CONFIG.read_text(encoding="utf-8")
    for k in (
        "MW_TENANT_REQUIRED",
        "MW_CACHE_ENABLED",
        "MW_CACHE_TTL_SECONDS",
        "MW_AUDIT_ENABLED",
    ):
        assert k in text
    assert "60" in text
    assert "[mw-config]" in text
    assert "scoped_user" in text or "__" in text


def test_env_example_mw():
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    assert "MW_TENANT_REQUIRED" in text
    assert "MW_CACHE_TTL_SECONDS" in text
