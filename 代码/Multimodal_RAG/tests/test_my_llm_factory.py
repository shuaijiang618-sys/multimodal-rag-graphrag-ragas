import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.settings import ConfigMissingError, clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "LLM_PROVIDER",
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "ENABLE_MULTIMODAL",
        "ALIBABA_API_KEY",
        "ALIBABA_BASE_URL",
        "ENABLE_WEB_SEARCH",
        "ZHIPU_API_KEY",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    yield
    clear_settings_cache()
    my_llm.reset_llm_clients()


def test_import_my_llm_does_not_require_keys():
    import importlib
    import my_llm

    importlib.reload(my_llm)
    assert hasattr(my_llm, "get_llm")


def test_get_llm_requires_keys():
    import my_llm

    my_llm.reset_llm_clients()
    with pytest.raises(ConfigMissingError):
        my_llm.get_llm()


def test_get_llm_builds_with_settings(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.com/v1")
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    fake = MagicMock()
    with patch.object(my_llm, "ChatOpenAI", return_value=fake) as ctor:
        assert my_llm.get_llm() is fake
        ctor.assert_called_once()
        assert ctor.call_args.kwargs["api_key"] == "sk"
        assert ctor.call_args.kwargs["base_url"] == "https://example.com/v1"


def test_multimodal_disabled(monkeypatch):
    monkeypatch.setenv("ENABLE_MULTIMODAL", "false")
    clear_settings_cache()
    import my_llm

    my_llm.reset_llm_clients()
    with pytest.raises(ConfigMissingError):
        my_llm.get_multimodal_llm()
