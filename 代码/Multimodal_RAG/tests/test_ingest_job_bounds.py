import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import ingest_jobs as ij


@pytest.fixture
def mgr_factory():
    created = []

    def _make(**kw):
        m = ij.reset_for_tests(auto_start=True, **kw)
        created.append(m)
        return m

    yield _make
    ij.reset_for_tests(auto_start=False)


def _wait_status(mgr, jid, *statuses, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        rec = mgr.get_job(jid)
        if rec.status in statuses:
            return rec
        time.sleep(0.05)
    return mgr.get_job(jid)


def test_max_running_bound(mgr_factory):
    gate = threading.Event()
    started = []

    def slow():
        started.append(1)
        gate.wait(timeout=3)

    mgr = mgr_factory(max_running=1, queue_max=8, timeout_ms=60000)
    j1 = mgr.submit_job(slow)
    j2 = mgr.submit_job(slow)
    time.sleep(0.3)
    running = sum(1 for j in (j1, j2) if mgr.get_job(j).status == "running")
    queued = sum(1 for j in (j1, j2) if mgr.get_job(j).status == "queued")
    assert running <= 1
    assert running + queued == 2
    gate.set()
    _wait_status(mgr, j1, "succeeded", "failed")
    _wait_status(mgr, j2, "succeeded", "failed")


def test_queue_full_rejects(mgr_factory):
    gate = threading.Event()

    def slow():
        gate.wait(timeout=3)

    mgr = mgr_factory(max_running=1, queue_max=1, timeout_ms=60000)
    mgr.submit_job(slow)  # running
    time.sleep(0.15)
    mgr.submit_job(slow)  # queued (fills Q=1)
    time.sleep(0.1)
    with pytest.raises(ij.IngestQueueFullError) as ei:
        mgr.submit_job(lambda: None)
    assert ei.value.user_message == ij.MSG_QUEUE_FULL
    gate.set()


def test_queue_max_zero_rejects_when_full(mgr_factory):
    gate = threading.Event()

    def slow():
        gate.wait(timeout=3)

    mgr = mgr_factory(max_running=1, queue_max=0, timeout_ms=60000)
    jid = mgr.submit_job(slow)
    time.sleep(0.2)
    assert mgr.get_job(jid).status == "running"
    with pytest.raises(ij.IngestQueueFullError):
        mgr.submit_job(lambda: None)
    gate.set()


def test_timeout_marks_failed(mgr_factory):
    def slow():
        time.sleep(2)

    mgr = mgr_factory(max_running=1, queue_max=2, timeout_ms=200)
    jid = mgr.submit_job(slow)
    rec = _wait_status(mgr, jid, "failed", "succeeded", timeout=5)
    assert rec.status == "failed"
    assert rec.error_code == "timeout"


def test_fault_fail_closed(mgr_factory):
    mgr = mgr_factory(max_running=1, queue_max=2, timeout_ms=60000)
    mgr.set_fault_for_tests(True)
    with pytest.raises(ij.IngestFaultError) as ei:
        mgr.submit_job(lambda: None)
    assert ei.value.user_message == ij.MSG_FAULT
