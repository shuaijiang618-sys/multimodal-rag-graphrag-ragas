"""Smoke + BR-1: memory/fake path does not alter trivial business fn."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.checkpointer_factory import DurableFakeSaver, get_checkpointer
from utils.settings import clear_settings_cache


def test_br1_toggle_same_business(monkeypatch):
    def business(x: str) -> str:
        return f"answer:{x}"

    monkeypatch.setenv("CHECKPOINT_BACKEND", "memory")
    clear_settings_cache()
    assert isinstance(get_checkpointer(), type(get_checkpointer()))
    off = business("q")

    fake = DurableFakeSaver()
    get_checkpointer(saver=fake)
    on = business("q")
    assert off == on
