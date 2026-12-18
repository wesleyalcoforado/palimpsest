"""Carry JobManager updates (worker thread) to a UI-thread callback."""
from PySide6.QtCore import QObject, Signal


class JobBridge(QObject):
    updated = Signal(object)

    def __init__(self, on_update, parent=None):
        super().__init__(parent)
        self.updated.connect(on_update)       # emitted from another thread -> queued to the UI thread

    def __call__(self, state) -> None:
        self.updated.emit(state)
