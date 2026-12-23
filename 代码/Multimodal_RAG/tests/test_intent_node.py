import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from graph.intent_node import (
    FakeIntentClassifier,
    IntentResult,
    intent_node,
    set_intent_classifier,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("INTENT_CONFIDENCE_THRESHOLD",):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    set_intent_classifier(None)
    yield
    set_intent_classifier(None)
    clear_settings_cache()


def test_only_image_short_circuit_no_classifier():
    called = {"n": 0}

    class Boom(FakeIntentClassifier):
        def classify(self, state, config=None):
            called["n"] += 1
            raise AssertionError("classifier must not run for only_image")

    set_intent_classifier(Boom())
    out = intent_node({"input_type": "only_image", "input_text": None, "input_image": "data:..."})
    assert called["n"] == 0
    assert out["intent"] == "image_search"
    assert out["intent_confidence"] == 1.0
    assert out["intent_routed"] == "image_search"


def test_fake_success_writes_state(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="chitchat", confidence=0.9, slots={"a": 1}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "hi"})
    assert out["intent"] == "chitchat"
    assert out["intent_confidence"] == 0.9
    assert out["intent_slots"] == {"a": 1}
    assert out["intent_routed"] == "chitchat"


def test_fake_low_confidence_routed_clarify(monkeypatch):
    monkeypatch.setenv("INTENT_CONFIDENCE_THRESHOLD", "0.65")
    clear_settings_cache()
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="kb_qa", confidence=0.5, slots={}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "kb_qa"
    assert out["intent_routed"] == "clarify"


def test_fake_error_degrades(caplog):
    set_intent_classifier(FakeIntentClassifier(error=RuntimeError("boom")))
    with caplog.at_level(logging.WARNING):
        out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "clarify"
    assert out["intent_confidence"] == 0.0
    assert out["intent_routed"] == "clarify"
    assert any("[intent-degraded]" in r.message for r in caplog.records)


def test_unknown_intent_forces_clarify():
    set_intent_classifier(
        FakeIntentClassifier(IntentResult(intent="weird_x", confidence=0.99, slots={}))
    )
    out = intent_node({"input_type": "has_text", "input_text": "q"})
    assert out["intent"] == "clarify"
    assert out["intent_confidence"] == 0.0
