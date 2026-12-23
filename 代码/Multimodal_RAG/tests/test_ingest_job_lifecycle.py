import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils import ingest_jobs as ij


@pytest.fixture
def mgr():
    m = ij.reset_for_tests(auto_start=False, max_running=1, queue_max=8, timeout_ms=60000)
    yield m
    ij.reset_for_tests(auto_start=False)


def test_submit_stays_queued_until_start(mgr):
    jid = mgr.submit_job(lambda: None)
    rec = mgr.get_job(jid)
    assert rec.status == "queued"
    assert rec.job_id == jid
    assert all(c in "0123456789abcdef" for c in jid)


def test_success_path(mgr):
    jid = mgr.submit_job(lambda: "ok")
    mgr.start_workers()
    deadline = time.time() + 5
    while time.time() < deadline:
        rec = mgr.get_job(jid)
        if rec.status in ("succeeded", "failed"):
            break
        time.sleep(0.05)
    rec = mgr.get_job(jid)
    assert rec.status == "succeeded"
    assert rec.error_code is None


def test_exec_error_no_secret_in_record(mgr):
    def boom():
        raise RuntimeError("secret sk-abcdefghijklmnopqrstuvwxyz")

    jid = mgr.submit_job(boom)
    mgr.start_workers()
    deadline = time.time() + 5
    while time.time() < deadline:
        rec = mgr.get_job(jid)
        if rec.status in ("succeeded", "failed"):
            break
        time.sleep(0.05)
    rec = mgr.get_job(jid)
    assert rec.status == "failed"
    assert rec.error_code == "exec_error"
    blob = f"{rec.job_id}{rec.status}{rec.error_code}"
    assert "sk-" not in blob
    assert ij.MSG_EXEC_FAILED == "建库作业执行失败。"


def test_unknown_job_id(mgr):
    with pytest.raises(ij.IngestJobNotFoundError) as ei:
        mgr.get_job("does-not-exist")
    assert ei.value.user_message == ij.MSG_NOT_FOUND
