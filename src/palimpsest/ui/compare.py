"""Before/after viewer: side by side or a draggable divider, with synchronised zoom and pan."""
import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from .image_view import MAX_REL_ZOOM, ImageView
from .i18n import tr
from .qimage import to_qimage


class CompareView(QWidget):
    state_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "divider"
        self._syncing = False
        self._before: "np.ndarray | None" = None
        self._after: "np.ndarray | None" = None
        self._qb = self._qa = None
        self._source_scale = 1.0
        self._state = None      # the view the user chose; never read back from the views (see view_state)

        self.v_before, self.v_after = ImageView(), ImageView()
        self.v_div = ImageView("divider")
        self._views = [self.v_before, self.v_after, self.v_div]

        side = QWidget()
        row = QBoxLayout(QBoxLayout.LeftToRight, side)
        self._row = row
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.v_before.set_captions(tr("Original"))
        self.v_after.set_captions(tr("Result"), left_accent=True)
        self.v_div.set_captions(tr("Original"), tr("Result"))
        for view in (self.v_before, self.v_after):
            row.addWidget(view, 1)

        self.stack = QStackedWidget()
        self.stack.addWidget(side)
        self.stack.addWidget(self.v_div)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack.setCurrentIndex(1)
        lay.addWidget(self.stack)
        for v in self._views:
            v.view_changed.connect(lambda v=v: self._sync(v))

    # ---- layout ---------------------------------------------------------------------------------
    def side_direction(self):
        return self._row.direction()

    def _relayout(self) -> None:
        """Put the two panes next to each other or one above the other, whichever shows
        the image larger in the space available."""
        if self._qb is None or self._qb.isNull():
            return
        w, h = self._qb.width(), self._qb.height()
        W, H = self.width(), self.height()
        gap = 6                                       # spacing between the two panes
        side_by_side = min((W - gap) / 2 / w, H / h)
        stacked = min(W / w, (H - gap) / 2 / h)
        want = QBoxLayout.LeftToRight if side_by_side >= stacked else QBoxLayout.TopToBottom
        if self._row.direction() != want:
            self._row.setDirection(want)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._relayout()

    # ---- images --------------------------------------------------------------------------------
    def set_before(self, arr: np.ndarray, scale: float = 1.0) -> None:
        keep = None if self._before is None else self.view_state()
        self._before, self._qb, self._source_scale = arr, to_qimage(arr), scale
        self._quiet(lambda: (self.v_before.set_images(self._qb),
                             self.v_div.set_images(self._qb, self._qa)))
        self._relayout()
        self._restore(keep)

    def set_after(self, arr: np.ndarray) -> None:
        keep = None if self._after is None else self.view_state()
        self._after, self._qa = arr, to_qimage(arr)
        self._quiet(lambda: (self.v_after.set_images(self._qa),
                             self.v_div.set_images(self._qb, self._qa)))
        self._restore(keep)

    def clear(self) -> None:
        self._before = self._after = self._qb = self._qa = None
        self._state = None
        for v in self._views:
            v.set_images(None)

    def before_array(self):
        return self._before

    def after_array(self):
        return self._after

    def _quiet(self, fn) -> None:
        """Run fn without letting scroll adjustments from a changed scene sync the other views."""
        self._syncing = True
        try:
            fn()
        finally:
            self._syncing = False

    def _restore(self, keep) -> None:
        self._sync_all(keep if keep is not None else (1.0, 0.5, 0.5))

    # ---- mode / view state -----------------------------------------------------------------------
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode not in ("side_by_side", "divider"):
            raise ValueError(mode)
        state = self.view_state()
        self._mode = mode
        self.stack.setCurrentIndex(0 if mode == "side_by_side" else 1)
        self._sync_all(state)

    def _active(self) -> ImageView:
        return self.v_before if self._mode == "side_by_side" else self.v_div

    def view_state(self):
        """(relative zoom, centre x, centre y). Reading the centre back from a view rounds it to a whole
        scroll step, so doing that on every preview update made the image creep; the state the user
        last chose is kept here and only user actions (or an explicit set) change it."""
        return self._state if self._state is not None else self._active().get_state()

    def before_view_state(self):
        return self.v_before.get_state()

    def after_view_state(self):
        return self.v_after.get_state()

    def before_view_scale(self) -> float:
        return self.v_before.scale_now()

    def _sync(self, src: ImageView) -> None:
        if self._syncing:
            return
        self._sync_all(src.get_state(), source=src)

    def _sync_all(self, state, source=None) -> None:
        self._state = state
        self._syncing = True
        try:
            for v in self._views:
                if v is not source:
                    v.set_state(state)
        finally:
            self._syncing = False
        self.state_changed.emit()

    # ---- zoom helpers --------------------------------------------------------------------------------
    def zoom_by(self, factor: float) -> None:
        rel, cx, cy = self.view_state()
        self._sync_all((max(1.0, min(MAX_REL_ZOOM, rel * factor)), cx, cy))

    def fit(self) -> None:
        self._sync_all((1.0, 0.5, 0.5))

    def actual_size(self) -> None:
        """One source pixel per screen pixel (previews are downscaled by `source_scale`)."""
        target = (1.0 / max(self._source_scale, 1e-6)) / self._active().fit_scale()
        _, cx, cy = self.view_state()
        self._sync_all((target, cx, cy))

    # ---- divider --------------------------------------------------------------------------------------------
    def set_divider(self, frac: float) -> None:
        self.v_div.set_divider(frac)

    def divider(self) -> float:
        return self.v_div.divider()
