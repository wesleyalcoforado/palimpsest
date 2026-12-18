"""Debounced, latest-wins preview rendering: a quick draft first, a refined image once idle."""
from PySide6.QtCore import QObject, QTimer, Signal

from ..core.recipe import Recipe
from . import workers


class PreviewScheduler(QObject):
    ready = Signal(object, int)     # (PreviewResult, size that was rendered)
    failed = Signal(object)

    def __init__(self, session, draft_side: int, refined_side: int,
                 draft_ms: int = 30, refine_ms: int = 300, parent=None):
        super().__init__(parent)
        self.session = session
        self.draft_side, self.refined_side = draft_side, refined_side
        self._latest: "tuple | None" = None
        self._gen = 0
        self._busy = False
        self._pending: "int | None" = None
        self._draft = QTimer(self, singleShot=True, interval=draft_ms)
        self._refine = QTimer(self, singleShot=True, interval=refine_ms)
        self._draft.timeout.connect(lambda: self._fire(self.draft_side))
        self._refine.timeout.connect(lambda: self._fire(self.refined_side))

    def request(self, page_id: str, recipe: Recipe) -> None:
        self._latest = (page_id, Recipe.from_json(recipe.to_json()))
        self._gen += 1
        self._draft.start()
        self._refine.start()

    def stop(self) -> None:
        self._draft.stop()
        self._refine.stop()
        self._pending = None
        self._gen += 1

    def _fire(self, size: int) -> None:
        if self._latest is None:
            return
        if self._busy:
            self._pending = size            # at most one render in flight; remember the latest ask
            return
        self._start(size)

    def _start(self, size: int) -> None:
        self._busy = True
        page_id, recipe = self._latest
        gen = self._gen
        workers.run_in_background(
            lambda progress, cancel: self.session.preview(page_id, recipe, size),
            on_done=lambda res: self._done(res, size, gen),
            on_error=self._error, priority=1, owner=self)

    def _done(self, res, size: int, gen: int) -> None:
        self._busy = False
        if gen == self._gen:
            self.ready.emit(res, size)
        self._next()

    def _error(self, exc) -> None:
        self._busy = False
        self.failed.emit(exc)
        self._next()

    def _next(self) -> None:
        if self._pending is not None:
            size, self._pending = self._pending, None
            self._start(size)
