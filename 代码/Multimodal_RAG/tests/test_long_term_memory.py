import logging
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.long_term_memory import (
    FakeLongTermMemory,
    build_context_time_filter,
    combine_user_and_ttl_filter,
    set_long_term_memory_store,
    should_write_long_term,
    ttl_cutoff_ms,
    write_long_term,
)
from utils.settings import clear_settings_cache


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in (
        "CTX_MEMORY_MIN_SCORE",
        "CTX_MEMORY_WRITE_WITHOUT_SCORE",
        "CTX_MEMORY_TTL_SECONDS",
    ):
        monkeypatch.delenv(k, raising=False)
    clear_settings_cache()
    set_long_term_memory_store(None)
    yield
    set_long_term_memory_store(None)
    clear_settings_cache()


def test_should_write_gates():
    assert should_write_long_term({"skip_long_term_memory": True})[1] == "short_path"
    assert should_write_long_term({"evaluate_score": None})[1] == "no_score"
    assert should_write_long_term({"evaluate_score": 0.5})[1] == "low_score"
    assert should_write_long_term({"evaluate_score": 0.7})[0] is True


def test_ttl_filter_and_cutoff():
    expr = build_context_time_filter(1_000_000, 100)
    assert "timestamp >=" in expr
    assert ttl_cutoff_ms(1_000_000, 100) == 1_000_000 - 100_000
    combined = combine_user_and_ttl_filter("alice", 1_000_000, 100)
    assert "user ==" in combined
    assert "timestamp >=" in combined


def test_write_and_user_isolation():
    store = FakeLongTermMemory()
    r = write_long_term(
        text="hello world",
        user="A",
        state={"evaluate_score": 0.9},
        store=store,
        now_ms=1_000_000,
    )
    assert r["written"] is True
    assert len(store.list_for_user("A", cutoff_ms=0)) == 1
    assert store.list_for_user("B", cutoff_ms=0) == []


def test_ttl_excludes_expired():
    store = FakeLongTermMemory()
    write_long_term(
        text="old",
        user="U",
        state={"evaluate_score": 0.9},
        store=store,
        now_ms=1_000,
    )
    cutoff = ttl_cutoff_ms(10_000_000, 100)
    assert store.list_for_user("U", cutoff_ms=cutoff) == []


def test_dedup_no_extra_row():
    store = FakeLongTermMemory()
    write_long_term(
        text="  same   text ",
        user="U",
        state={"evaluate_score": 0.9},
        store=store,
        now_ms=1_000_000,
    )
    r2 = write_long_term(
        text="same text",
        user="U",
        state={"evaluate_score": 0.9},
        store=store,
        now_ms=1_000_100,
    )
    assert r2["reason"] == "dedup"
    assert len(store.records) == 1
    assert store.records[0].timestamp_ms == 1_000_100


def test_short_path_skip(caplog):
    store = FakeLongTermMemory()
    with caplog.at_level(logging.INFO):
        r = write_long_term(
            text="x",
            user="U",
            state={"skip_long_term_memory": True, "evaluate_score": 0.99},
            store=store,
        )
    assert r["written"] is False
    assert store.records == []
    assert any("short_path" in r.message for r in caplog.records)
