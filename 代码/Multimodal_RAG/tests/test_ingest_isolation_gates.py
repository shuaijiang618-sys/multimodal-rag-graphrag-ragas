import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import admission_control as ac
from utils import ingest_jobs as ij


def test_ingest_jobs_does_not_call_qa_admission():
    src = (ROOT / "utils" / "ingest_jobs.py").read_text(encoding="utf-8")
    assert "run_qa_guarded" not in src
    assert "admit_or_reject" not in src


def test_queue_full_admission_still_responsive():
    """AC-I2 / Plan D19: after ingest queue full, real Admission.try_enter still works."""
    gate = threading.Event()

    def slow():
        gate.wait(timeout=5)

    mgr = ij.reset_for_tests(auto_start=True, max_running=1, queue_max=1, timeout_ms=60000)
    try:
        mgr.submit_job(slow)
        time.sleep(0.15)
        mgr.submit_job(slow)  # fills queue
        time.sleep(0.05)
        with pytest.raises(ij.IngestQueueFullError):
            mgr.submit_job(lambda: None)

        ctrl = ac.reset_for_tests(global_concurrency=2, user_max=10, window_seconds=60)
        try:
            ticket = ctrl.try_enter("ingest-isolation-user")
            assert ticket is not None
            ticket.release()
        except ac.RateLimitedError:
            # also acceptable: rate layer responded
            pass
    finally:
        gate.set()
        ij.reset_for_tests(auto_start=False)
