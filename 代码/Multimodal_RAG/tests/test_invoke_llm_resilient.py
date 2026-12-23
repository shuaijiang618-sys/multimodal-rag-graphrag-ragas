import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from my_llm import invoke_llm_resilient
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("DEP_RETRY_BACKOFF_MS", "1")
    monkeypatch.setenv("DEP_TIMEOUT_LLM_MS", "80")
    monkeypatch.setenv("DEP_MAX_RETRIES", "1")
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_invoke_success():
    llm = MagicMock()
    llm.invoke.return_value = "ok"
    assert invoke_llm_resilient(llm, ["hi"]) == "ok"
    assert llm.invoke.call_count == 1


def test_invoke_timeout_exhausted():
    llm = MagicMock()
    llm.invoke.side_effect = lambda *_a, **_k: time.sleep(0.5)
    with pytest.raises(DependencyExhaustedError) as ei:
        invoke_llm_resilient(llm, ["hi"])
    assert isinstance(ei.value.cause, DependencyTimeoutError)


def test_invoke_429_retries():
    llm = MagicMock()
    llm.invoke.side_effect = RuntimeError("HTTP 429")
    with pytest.raises(DependencyExhaustedError):
        invoke_llm_resilient(llm, ["hi"])
    assert llm.invoke.call_count == 2  # 1 + max_retries(1)
