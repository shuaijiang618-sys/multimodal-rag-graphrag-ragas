import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import qa_cache as qc


def test_same_tenant_hit():
    c = qc.reset_for_tests(ttl_seconds=60)
    c.set("A", "u", "text", "hello world", "ans")
    assert c.get("A", "u", "text", "hello   world") == "ans"


def test_cross_tenant_miss():
    c = qc.reset_for_tests(ttl_seconds=60)
    c.set("A", "u", "text", "q", "secret-A")
    assert c.get("B", "u", "text", "q") is None


def test_expire():
    c = qc.reset_for_tests(ttl_seconds=1)
    c.set("A", "u", "text", "q", "x", ttl_seconds=1)
    time.sleep(1.1)
    assert c.get("A", "u", "text", "q") is None


def test_fault_degrades():
    c = qc.reset_for_tests(ttl_seconds=60, fault=True)
    c.set("A", "u", "text", "q", "x")
    assert c.get("A", "u", "text", "q") is None
