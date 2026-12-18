"""One background worker running jobs in order, with progress and cancel."""
import queue
import threading
import uuid
from dataclasses import dataclass, replace
from typing import Any, Callable

from .weights import Cancelled


@dataclass
class JobState:
    id: str
    state: str = "queued"          # queued | running | done | error | cancelled
    progress: float = 0.0
    result: Any = None
    error: "str | None" = None


class JobManager:
    def __init__(self):
        self._q: "queue.Queue" = queue.Queue()
        self._jobs: "dict[str, JobState]" = {}
        self._cancel: "dict[str, threading.Event]" = {}
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="palimpsest-jobs")
        self._thread.start()

    def submit(self, fn: Callable, on_update: "Callable[[JobState], None] | None" = None) -> str:
        job_id = uuid.uuid4().hex[:12]
        with self._lock:
            self._jobs[job_id] = JobState(job_id)
            self._cancel[job_id] = threading.Event()
        self._q.put((job_id, fn, on_update))
        return job_id

    def get(self, job_id: str) -> JobState:
        with self._lock:
            return replace(self._jobs[job_id])

    def cancel(self, job_id: str) -> None:
        with self._lock:
            ev = self._cancel.get(job_id)
        if ev:
            ev.set()

    def close(self) -> None:
        self._q.put(None)

    # ------------------------------------------------------------------
    def _set(self, job_id, on_update, **changes):
        with self._lock:
            st = self._jobs[job_id]
            for k, v in changes.items():
                setattr(st, k, v)
            snap = replace(st)
        if on_update:
            try:
                on_update(snap)
            except Exception:
                pass            # a broken listener must not kill the worker

    def _loop(self):
        while True:
            item = self._q.get()
            if item is None:
                return
            job_id, fn, on_update = item
            cancel = self._cancel[job_id]
            if cancel.is_set():
                self._set(job_id, on_update, state="cancelled")
                continue
            self._set(job_id, on_update, state="running")
            try:
                result = fn(lambda f: self._set(job_id, on_update, progress=float(f)), cancel)
            except Cancelled:
                self._set(job_id, on_update, state="cancelled")
            except BaseException as e:      # reported, never raised into callers
                self._set(job_id, on_update, state="error", error=f"{type(e).__name__}: {e}")
            else:
                # A job that finished its work is done, even if a cancel arrived at the very
                # end: its output exists, so calling it "cancelled" would misreport it.
                self._set(job_id, on_update, state="done", progress=1.0, result=result)
