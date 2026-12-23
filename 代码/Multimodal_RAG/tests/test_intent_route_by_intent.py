import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.all_router import normalize_intent, resolve_routed_intent, route_by_intent
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "INTENT_CONFIDENCE_THRESHOLD",
        "ENABLE_WEB_SEARCH",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    yield
    clear_settings_cache()


def test_normalize_multi_hop():
    assert normalize_intent("multi_hop") == "kb_qa"


def test_normalize_ops_ingest():
    assert normalize_intent("ops_ingest") == "refuse"


def test_normalize_unknown():
    assert normalize_intent("foo_bar") == "clarify"


def test_resolve_low_confidence_clarify():
    assert resolve_routed_intent("kb_qa", 0.5, 0.65) == "clarify"


def test_resolve_ge_threshold_keeps():
    assert resolve_routed_intent("kb_qa", 0.65, 0.65) == "kb_qa"


def test_route_low_confidence_clarify_node(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    state = {"intent": "kb_qa", "intent_confidence": 0.4}
    assert route_by_intent(state) == "clarify_node"


def test_route_multi_hop_to_first_chatbot(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    state = {"intent": "multi_hop", "intent_confidence": 0.9}
    assert route_by_intent(state) == "first_chatbot"


def test_route_web_fallback_enabled(monkeypatch):
    monkeypatch.setenv("ENABLE_WEB_SEARCH", "true")
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    state = {"intent": "web_fallback", "intent_confidence": 0.9}
    assert route_by_intent(state) == "fourth_chatbot"


def test_route_web_fallback_disabled(monkeypatch):
    monkeypatch.setenv("ENABLE_WEB_SEARCH", "false")
    clear_settings_cache()
    state = {"intent": "web_fallback", "intent_confidence": 0.9}
    assert route_by_intent(state) == "web_disabled_node"


def test_route_unknown_clarify_node():
    state = {"intent": "not_a_real_intent", "intent_confidence": 0.99}
    assert route_by_intent(state) == "clarify_node"
