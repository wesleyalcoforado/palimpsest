"""Run core calls off the UI thread; results come back on the UI thread."""
import threading
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

# Secondary threads get only 512 KB of stack on macOS, and OpenBLAS (np.linalg.inv, used by the
# alignment step) needs more: the whole app died with SIGBUS. Give every worker thread 16 MB.
WORKER_STACK = 16 * 1024 * 1024
threading.stack_size(WORKER_STACK)          # Python threads (the job manager) created from now on

# pypdfium2 is not thread-safe, so every Session call that may decode a page
# goes through this single-threaded pool. Higher priority runs first.
SESSION_POOL = QThreadPool()
SESSION_POOL.setMaxThreadCount(1)
SESSION_POOL.setStackSize(WORKER_STACK)

# Downloads and file imports must not queue behind previews.
IO_POOL = QThreadPool()
IO_POOL.setMaxThreadCount(2)
IO_POOL.setStackSize(WORKER_STACK)


class Handle(QObject):
    """Lives in the UI thread; its slots are therefore queued from the worker thread."""

    _done = Signal(object)
    _error = Signal(object)
    _progress = Signal(float)

    def __init__(self, on_done, on_error, on_progress):
        super().__init__()
        self.cancel_event = threading.Event()
        self._on_done, self._on_error, self._on_progress = on_done, on_error, on_progress
        self._done.connect(self._handle_done)
        self._error.connect(self._handle_error)
        self._progress.connect(self._handle_progress)
        self.finished = False

    def cancel(self) -> None:
        self.cancel_event.set()

    @Slot(object)
    def _handle_done(self, result):
        self.finished = True
        if self._on_done and not self.cancel_event.is_set():
            self._on_done(result)

    @Slot(object)
    def _handle_error(self, exc):
        self.finished = True
        if self._on_error and not self.cancel_event.is_set():
            self._on_error(exc)

    @Slot(float)
    def _handle_progress(self, f):
        if self._on_progress and not self.cancel_event.is_set():
            self._on_progress(f)


class _Task(QRunnable):
    def __init__(self, fn, handle: Handle):
        super().__init__()
        self.fn, self.handle = fn, handle

    def run(self):
        h = self.handle
        try:
            result = self.fn(h._progress.emit, h.cancel_event)
        except BaseException as e:      # reported to the UI, never lost
            h._error.emit(e)
        else:
            h._done.emit(result)


_ALIVE: "set[Handle]" = set()


def run_in_background(fn: Callable, on_done=None, on_error=None, on_progress=None,
                      priority: int = 0, pool: "QThreadPool | None" = None,
                      owner: "QObject | None" = None) -> Handle:
    """fn(progress, cancel) runs in a worker thread; callbacks run on the UI thread.

    If `owner` (a QObject) is destroyed before the work finishes, the callbacks are
    dropped instead of calling into a deleted widget."""
    handle = Handle(on_done, on_error, on_progress)
    if owner is not None:
        owner.destroyed.connect(handle.cancel_event.set)
    _ALIVE.add(handle)
    handle._done.connect(lambda *_: _ALIVE.discard(handle))
    handle._error.connect(lambda *_: _ALIVE.discard(handle))
    (pool or SESSION_POOL).start(_Task(fn, handle), priority)
    return handle
