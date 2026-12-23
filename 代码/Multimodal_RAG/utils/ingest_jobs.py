"""In-process ingest job manager (Plan D4–D15, D20–D21, D28)."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FuturesTimeout
from dataclasses import dataclass
from typing import Any, Callable, Optional

from utils.settings import get_settings

logger = logging.getLogger(__name__)

MSG_QUEUE_FULL = "建库任务队列已满，请稍后再试。"
MSG_FAULT = "建库服务暂时不可用，请稍后再试。"
MSG_NOT_FOUND = "建库作业不存在。"
MSG_EXEC_FAILED = "建库作业执行失败。"

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"


class IngestQueueFullError(Exception):
    def __init__(self, user_message: str = MSG_QUEUE_FULL):
        self.user_message = user_message
        super().__init__(user_message)


class IngestFaultError(Exception):
    def __init__(self, user_message: str = MSG_FAULT):
        self.user_message = user_message
        super().__init__(user_message)


class IngestJobNotFoundError(Exception):
    def __init__(self, user_message: str = MSG_NOT_FOUND):
        self.user_message = user_message
        super().__init__(user_message)


@dataclass
class JobRecord:
    job_id: str
    status: str
    error_code: Optional[str]
    created_at: float
    updated_at: float


class IngestJobManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, JobRecord] = {}
        self._queue: deque[str] = deque()
        self._runners: dict[str, Callable[[], Any]] = {}
        self._fault = False
        self._max_running = 2
        self._queue_max = 8
        self._timeout_ms = 600000
        self._sem: threading.BoundedSemaphore | None = None
        self._workers: list[threading.Thread] = []
        self._stop = threading.Event()
        self._wake = threading.Condition(self._lock)
        self._executor: ThreadPoolExecutor | None = None
        self._started = False

    def _apply_limits(
        self,
        *,
        max_running: int | None = None,
        queue_max: int | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        s = get_settings()
        self._max_running = int(max_running if max_running is not None else s.ingest_max_running)
        self._queue_max = int(queue_max if queue_max is not None else s.ingest_queue_max)
        self._timeout_ms = int(timeout_ms if timeout_ms is not None else s.ingest_job_timeout_ms)
        if self._max_running < 1:
            self._max_running = 1
        self._sem = threading.BoundedSemaphore(self._max_running)

    def start_workers(self) -> None:
        with self._lock:
            if self._started:
                return
            if self._sem is None:
                self._apply_limits(
                    max_running=self._max_running,
                    queue_max=self._queue_max,
                    timeout_ms=self._timeout_ms,
                )
            self._stop.clear()
            self._executor = ThreadPoolExecutor(max_workers=max(self._max_running * 2, 2))
            n = max(self._max_running, 1)
            self._workers = []
            for i in range(n):
                t = threading.Thread(
                    target=self._worker_loop,
                    name=f"ingest-worker-{i}",
                    daemon=True,
                )
                t.start()
                self._workers.append(t)
            self._started = True
            self._wake.notify_all()

    def _counts(self) -> tuple[int, int]:
        running = sum(1 for r in self._jobs.values() if r.status == STATUS_RUNNING)
        queued = sum(1 for r in self._jobs.values() if r.status == STATUS_QUEUED)
        return running, queued

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            job_id: str | None = None
            runner: Callable[[], Any] | None = None
            try:
                with self._wake:
                    while not self._stop.is_set() and not self._queue:
                        self._wake.wait(timeout=0.2)
                    if self._stop.is_set():
                        return
                    if not self._queue:
                        continue
                    job_id = self._queue.popleft()
                    runner = self._runners.pop(job_id, None)
                    rec = self._jobs.get(job_id)
                    if rec is None or runner is None:
                        continue
                    assert self._sem is not None
                # acquire outside condition but after dequeue reservation
                assert self._sem is not None
                while not self._stop.is_set():
                    if self._sem.acquire(timeout=0.2):
                        break
                else:
                    with self._wake:
                        if job_id and runner is not None:
                            self._queue.appendleft(job_id)
                            self._runners[job_id] = runner
                        self._wake.notify()
                    continue
                with self._lock:
                    rec = self._jobs.get(job_id)
                    if rec is None:
                        self._sem.release()
                        continue
                    rec.status = STATUS_RUNNING
                    rec.updated_at = time.time()
            except Exception:
                self._mark_fault()
                logger.warning("[ingest-job] result=fault")
                continue

            try:
                self._run_with_timeout(job_id, runner)  # type: ignore[arg-type]
            finally:
                if self._sem is not None:
                    try:
                        self._sem.release()
                    except ValueError:
                        pass
                with self._wake:
                    self._wake.notify()

    def _run_with_timeout(self, job_id: str, runner: Callable[[], Any]) -> None:
        assert self._executor is not None
        fut: Future = self._executor.submit(runner)
        timeout_s = max(self._timeout_ms / 1000.0, 0.001)
        try:
            fut.result(timeout=timeout_s)
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                rec.status = STATUS_SUCCEEDED
                rec.error_code = None
                rec.updated_at = time.time()
        except FuturesTimeout:
            logger.warning("[ingest-job] result=timeout id=%s", job_id)
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                rec.status = STATUS_FAILED
                rec.error_code = "timeout"
                rec.updated_at = time.time()
        except Exception:
            logger.warning("[ingest-job] result=failed id=%s", job_id)
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is None:
                    return
                rec.status = STATUS_FAILED
                rec.error_code = "exec_error"
                rec.updated_at = time.time()

    def _mark_fault(self) -> None:
        with self._lock:
            self._fault = True

    def submit_job(self, runner: Callable[[], Any], *, meta: Any = None) -> str:
        _ = meta
        with self._wake:
            if self._fault:
                logger.warning("[ingest-job] result=fault")
                raise IngestFaultError(MSG_FAULT)
            running_count, queued_count = self._counts()
            # Q=0: no parking; reject when concurrency already full (B-6)
            if self._queue_max == 0:
                if running_count >= self._max_running:
                    logger.warning("[ingest-job] result=queue_full")
                    raise IngestQueueFullError(MSG_QUEUE_FULL)
            elif queued_count >= self._queue_max:
                logger.warning("[ingest-job] result=queue_full")
                raise IngestQueueFullError(MSG_QUEUE_FULL)
            job_id = uuid.uuid4().hex
            now = time.time()
            rec = JobRecord(
                job_id=job_id,
                status=STATUS_QUEUED,
                error_code=None,
                created_at=now,
                updated_at=now,
            )
            self._jobs[job_id] = rec
            self._runners[job_id] = runner
            self._queue.append(job_id)
            self._wake.notify()
            return job_id

    def get_job(self, job_id: str) -> JobRecord:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                logger.warning("[ingest-job] result=unknown_id")
                raise IngestJobNotFoundError(MSG_NOT_FOUND)
            return JobRecord(
                job_id=rec.job_id,
                status=rec.status,
                error_code=rec.error_code,
                created_at=rec.created_at,
                updated_at=rec.updated_at,
            )

    def set_fault_for_tests(self, fault: bool = True) -> None:
        with self._lock:
            self._fault = bool(fault)

    def reset_for_tests(
        self,
        *,
        auto_start: bool = True,
        max_running: int | None = None,
        queue_max: int | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        with self._lock:
            self._stop.set()
            self._wake.notify_all()
        for t in list(self._workers):
            t.join(timeout=2.0)
        if self._executor is not None:
            try:
                self._executor.shutdown(wait=False, cancel_futures=True)
            except TypeError:
                self._executor.shutdown(wait=False)
        with self._lock:
            self._jobs.clear()
            self._queue.clear()
            self._runners.clear()
            self._fault = False
            self._workers = []
            self._started = False
            self._executor = None
            self._stop.clear()
            self._apply_limits(
                max_running=max_running,
                queue_max=queue_max,
                timeout_ms=timeout_ms,
            )
        if auto_start:
            self.start_workers()


_manager: IngestJobManager | None = None
_manager_lock = threading.Lock()


def get_ingest_job_manager() -> IngestJobManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = IngestJobManager()
            _manager._apply_limits()
            _manager.start_workers()
        return _manager


def reset_for_tests(
    *,
    auto_start: bool = True,
    max_running: int | None = None,
    queue_max: int | None = None,
    timeout_ms: int | None = None,
) -> IngestJobManager:
    mgr = get_ingest_job_manager()
    mgr.reset_for_tests(
        auto_start=auto_start,
        max_running=max_running,
        queue_max=queue_max,
        timeout_ms=timeout_ms,
    )
    return mgr
