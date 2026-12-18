"""Strip of page thumbnails that can sit on any side of the image, collapse in place and be dragged."""
from PySide6.QtCore import QMimeData, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QBoxLayout, QLabel, QListView, QListWidget,
                               QListWidgetItem, QToolButton, QWidget)

from . import icons, workers
from .qimage import to_qimage
from .i18n import tr

THUMB = QSize(84, 64)
STRIP_MIME = "application/x-palimpsest-strip"
POSITIONS = ("left", "right", "top", "bottom")
COLLAPSED = 52


def drop_zone(x: float, y: float, width: float, height: float) -> str:
    """The side of the area nearest to a point (relative distances, so wide areas stay fair)."""
    d = {"left": x / width, "right": (width - x) / width, "top": y / height, "bottom": (height - y) / height}
    return min(d, key=d.get)


class _Grip(QToolButton):
    """Six dots: press and drag to move the strip to another side."""
    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, strip, parent=None):
        super().__init__(parent)
        self._strip = strip
        self._press: "QPoint | None" = None
        self.setAutoRaise(True)
        self.setFixedSize(30, 28)
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip(tr("Drag to move the thumbnails to another side"))

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#c4c6cf" if self.underMouse() else "#8a8c94"))
        cx, cy = self.width() / 2, self.height() / 2
        for dx in (-3.5, 3.5):
            for dy in (-6, 0, 6):
                p.drawEllipse(QRectF(cx + dx - 1.6, cy + dy - 1.6, 3.2, 3.2))

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self._press = e.position().toPoint()

    def mouseMoveEvent(self, e) -> None:
        if self._press is None or not (e.buttons() & Qt.LeftButton):
            return
        if (e.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        self._press = None
        self.drag_started.emit()
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(STRIP_MIME, b"1")
        drag.setMimeData(mime)
        shot = self._strip.grab().scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        drag.setPixmap(shot)
        drag.setHotSpot(QPoint(shot.width() // 2, 14))
        drag.exec(Qt.MoveAction)
        self.drag_finished.emit()

    def mouseReleaseEvent(self, e) -> None:
        self._press = None


class DropOverlay(QWidget):
    """Covers the image area while the strip is dragged and shows where it would land."""
    zone_chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._zone: "str | None" = None
        self.hide()

    def _zone_at(self, pos) -> str:
        return drop_zone(pos.x(), pos.y(), max(1, self.width()), max(1, self.height()))

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasFormat(STRIP_MIME):
            e.acceptProposedAction()
            self._zone = self._zone_at(e.position().toPoint())
            self.update()

    def dragMoveEvent(self, e) -> None:
        self._zone = self._zone_at(e.position().toPoint())
        e.acceptProposedAction()
        self.update()

    def dragLeaveEvent(self, e) -> None:
        self._zone = None
        self.update()

    def dropEvent(self, e) -> None:
        zone = self._zone_at(e.position().toPoint())
        self._zone = None
        e.acceptProposedAction()
        self.hide()
        self.zone_chosen.emit(zone)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(14, 15, 18, 150))
        w, h = self.width(), self.height()
        bands = {"left": (0, 0, w * 0.22, h), "right": (w * 0.78, 0, w * 0.22, h),
                 "top": (0, 0, w, h * 0.22), "bottom": (0, h * 0.78, w, h * 0.22)}
        for name, (x, y, bw, bh) in bands.items():
            on = name == self._zone
            p.setPen(QColor("#4da3ff") if on else QColor(255, 255, 255, 60))
            p.setBrush(QColor(77, 163, 255, 120) if on else QColor(255, 255, 255, 18))
            p.drawRoundedRect(QRectF(x + 6, y + 6, bw - 12, bh - 12), 8, 8)


class Filmstrip(QWidget):
    page_selected = Signal(str)          # the user picked a page
    collapse_toggled = Signal()          # the user clicked the fold/unfold button
    drag_started = Signal()
    drag_finished = Signal()

    def __init__(self, session, page_ids, position: str = "left", collapsed: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("strip")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.session = session
        self.position = position
        self.collapsed = collapsed
        self.orientation = "vertical"
        self._ids = list(page_ids)
        self._thumbs: "set[int]" = set()
        self._results: "set[str]" = set()            # pages whose icon shows the result, not the original

        self.grip = _Grip(self)
        self.grip.drag_started.connect(self.drag_started)
        self.grip.drag_finished.connect(self.drag_finished)
        self.collapse_button = QToolButton()
        self.collapse_button.setAutoRaise(True)
        self.collapse_button.clicked.connect(self.collapse_toggled)
        self.title = QLabel(tr("Pages"))
        self.title.setStyleSheet("color:#8a8c94;")

        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setMovement(QListView.Static)
        self.list.setIconSize(THUMB)
        self.list.setGridSize(QSize(THUMB.width() + 14, THUMB.height() + 14))
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setUniformItemSizes(True)
        self.list.setWrapping(False)
        self.list.setSpacing(2)
        self.list.currentItemChanged.connect(self._changed)

        self._box = QBoxLayout(QBoxLayout.TopToBottom, self)
        self._box.setContentsMargins(6, 6, 6, 6)
        self._head = QBoxLayout(QBoxLayout.LeftToRight)
        self._head.addWidget(self.grip)
        self._head.addWidget(self.collapse_button)
        self._head.addWidget(self.title)
        self._head.addStretch(1)
        self._box.addLayout(self._head)
        self._box.addWidget(self.list, 1)

        placeholder = QPixmap(THUMB)
        placeholder.fill(Qt.darkGray)
        for i, pid in enumerate(self._ids):
            item = QListWidgetItem(QIcon(placeholder), "")
            item.setData(Qt.UserRole, pid)
            item.setSizeHint(self.list.gridSize())
            self.list.addItem(item)
            self._load_thumb(i, pid)
        for pid, arr in getattr(session, "result_thumbs", {}).items():
            if pid in self._ids:
                self.set_result(pid, arr, remember=False)
        self.set_placement(position, collapsed)

    # ---- layout --------------------------------------------------------------------------
    def set_placement(self, position: str, collapsed: bool) -> None:
        if position not in POSITIONS:
            raise ValueError(position)
        self.position, self.collapsed = position, collapsed
        vertical = position in ("left", "right")
        self.orientation = "vertical" if vertical else "horizontal"
        self.list.setVisible(not collapsed)
        self.title.setVisible(collapsed and not vertical)
        self.list.setFlow(QListView.TopToBottom if vertical else QListView.LeftToRight)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff if vertical else Qt.ScrollBarAsNeeded)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if vertical else Qt.ScrollBarAlwaysOff)
        self._box.setDirection(QBoxLayout.TopToBottom if vertical else QBoxLayout.LeftToRight)
        row_header = vertical != collapsed          # a row when expanded-vertical or collapsed-horizontal
        self._head.setDirection(QBoxLayout.LeftToRight if row_header else QBoxLayout.TopToBottom)
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        if vertical:
            w = COLLAPSED if collapsed else THUMB.width() + 46
            self.setMinimumWidth(w)
            self.setMaximumWidth(w)
        else:
            h = 44 if collapsed else THUMB.height() + 62
            self.setMinimumHeight(h)
            self.setMaximumHeight(h)
        toward = {"left": "angle-double-left", "right": "angle-double-right",
                  "top": "angle-up", "bottom": "angle-down"}
        away = {"left": "angle-double-right", "right": "angle-double-left",
                "top": "angle-down", "bottom": "angle-up"}
        self.collapse_button.setIcon(icons.icon((away if collapsed else toward)[position]))
        self.collapse_button.setToolTip(tr("Collapse or expand the thumbnails"))
        if not collapsed and self.list.currentItem():
            self.list.scrollToItem(self.list.currentItem())

    # ---- content -----------------------------------------------------------------------------
    def _load_thumb(self, i: int, pid: str) -> None:
        workers.run_in_background(
            lambda progress, cancel: str(self.session.thumbnail(pid)),
            on_done=lambda path, i=i: self._set_thumb(i, path),
            on_error=lambda exc, i=i: self._thumb_failed(i, exc), priority=-1, owner=self)

    def _set_thumb(self, i: int, path: str) -> None:
        if i < self.list.count() and self._ids[i] not in self._results:
            self.list.item(i).setIcon(QIcon(QPixmap(path)))
            self._thumbs.add(i)

    def _thumb_failed(self, i: int, exc) -> None:
        if i < self.list.count():
            self.list.item(i).setToolTip(str(exc) or type(exc).__name__)

    def refresh(self, page_id: str) -> None:
        """Re-read one thumbnail (after a turn or mirror)."""
        if page_id in self._ids:
            i = self._ids.index(page_id)
            self._results.discard(page_id)
            getattr(self.session, "result_thumbs", {}).pop(page_id, None)
            self._thumbs.discard(i)
            self._load_thumb(i, page_id)

    def set_result(self, page_id: str, arr, remember: bool = True) -> None:
        """Show the page as its recipe renders it (a small array), in place of the original."""
        if page_id not in self._ids:
            return
        h, w = arr.shape[:2]
        k = 2 * max(THUMB.width(), THUMB.height()) / max(h, w)
        if k < 1:
            import cv2
            arr = cv2.resize(arr, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA)
        i = self._ids.index(page_id)
        self.list.item(i).setIcon(QIcon(QPixmap.fromImage(to_qimage(arr))))
        self._results.add(page_id)
        self._thumbs.add(i)
        if remember and hasattr(self.session, "result_thumbs"):
            self.session.result_thumbs[page_id] = arr

    def has_result(self, page_id: str) -> bool:
        return page_id in self._results

    def has_thumbnail(self, i: int) -> bool:
        return i in self._thumbs

    def page_ids(self) -> "list[str]":
        return list(self._ids)

    def current_id(self) -> "str | None":
        it = self.list.currentItem()
        return None if it is None else it.data(Qt.UserRole)

    def set_current(self, page_id: str) -> None:
        """Follow the editor without telling it back."""
        if page_id in self._ids:
            self.list.blockSignals(True)
            self.list.setCurrentRow(self._ids.index(page_id))
            self.list.blockSignals(False)
            self.list.scrollToItem(self.list.currentItem())

    def select(self, page_id: str) -> None:
        """What a click does."""
        if page_id in self._ids and page_id != self.current_id():
            self.list.setCurrentRow(self._ids.index(page_id))

    def _changed(self, cur, _prev) -> None:
        if cur is not None:
            self.page_selected.emit(cur.data(Qt.UserRole))
