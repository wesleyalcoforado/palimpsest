"""Library screen: a grid of page thumbnails."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListView, QMenu,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from . import icons, workers
from .i18n import tr

THUMB = QSize(180, 140)


class LibraryView(QWidget):
    open_page = Signal(str)
    open_folder_requested = Signal()
    open_file_requested = Signal()
    selection_changed = Signal()
    pair_requested = Signal()
    apply_requested = Signal()
    export_requested = Signal()

    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self._ids: "list[str]" = []
        self._thumb_done: "set[int]" = set()
        self._thumb_failed: "set[int]" = set()
        self._notice_kind = ""
        self._message_kind = "hint"            # hint | busy | error

        top = QHBoxLayout()
        top.setContentsMargins(12, 10, 12, 6)
        top.setSpacing(8)
        self.btn_open = QPushButton(icons.icon("folder-open"), " " + tr("Open…"))
        self.btn_open.setProperty("primary", True)
        self.open_menu = QMenu(self.btn_open)
        self.open_menu.addAction(tr("Image or PDF…"), self.open_file_requested.emit)
        self.open_menu.addAction(tr("Folder of images…"), self.open_folder_requested.emit)
        self.btn_open.setMenu(self.open_menu)
        self.sel_label = QLabel("")
        self.sel_label.setObjectName("status")
        self.pair_button = QPushButton(icons.icon("files-landscapes"), " " + tr("Pair…"))
        self.apply_button = QPushButton(icons.icon("paint-tool"), " " + tr("Apply recipe…"))
        self.export_button = QPushButton(icons.icon("file-alt"), " " + tr("Export…"))
        self.pair_button.setToolTip(tr("Select a page and its other side"))
        self.pair_button.clicked.connect(self.pair_requested)
        self.apply_button.clicked.connect(self.apply_requested)
        self.export_button.clicked.connect(self.export_requested)
        top.addWidget(self.btn_open)
        top.addStretch(1)
        top.addWidget(self.sel_label)
        for b in (self.pair_button, self.apply_button, self.export_button):
            top.addWidget(b)

        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setIconSize(THUMB)
        self.grid.setGridSize(QSize(THUMB.width() + 24, THUMB.height() + 44))
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setUniformItemSizes(True)
        self.grid.itemActivated.connect(self._activated)
        self.grid.itemSelectionChanged.connect(self._on_selection)

        self.notice = QLabel("")
        self.notice.setObjectName("status")
        self.notice.setWordWrap(True)
        self.notice.hide()
        self.message = QLabel(tr("Open an image, a folder of images or a PDF to begin. You can also drop them here."))
        self.message.setObjectName("message")
        self.message.setAlignment(Qt.AlignCenter)
        self.message.setWordWrap(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.notice)
        lay.addWidget(self.message)
        lay.addWidget(self.grid, 1)
        self.grid.hide()

    # ---- content ------------------------------------------------------------------
    def set_pages(self, pages) -> None:
        self.grid.clear()
        self._ids = [p.id for p in pages]
        self._thumb_done.clear()
        self._thumb_failed.clear()
        self.clear_notice()
        self._message_kind = "hint"
        self.message.setVisible(not pages)
        self.grid.setVisible(bool(pages))
        if not pages:
            self.message.setText(tr("No pages."))
        placeholder = QPixmap(THUMB)
        placeholder.fill(Qt.lightGray)
        for i, p in enumerate(pages):
            item = QListWidgetItem(QIcon(placeholder), p.label)
            item.setData(Qt.UserRole, p.id)
            item.setSizeHint(self.grid.gridSize())
            self.grid.addItem(item)
            workers.run_in_background(
                lambda progress, cancel, pid=p.id: str(self.session.thumbnail(pid)),
                on_done=lambda path, i=i: self._set_thumb(i, path),
                on_error=lambda exc, i=i: self._thumb_error(i, exc), priority=-1, owner=self)
        self._on_selection()

    def _set_thumb(self, i: int, path: str) -> None:
        if i < self.grid.count():
            self.grid.item(i).setIcon(QIcon(QPixmap(path)))
            self._thumb_done.add(i)

    def _thumb_error(self, i: int, exc) -> None:
        if i < self.grid.count():
            pm = QPixmap(THUMB)
            pm.fill(QColor(120, 60, 60))
            p = QPainter(pm)
            p.setPen(Qt.white)
            p.drawText(pm.rect(), Qt.AlignCenter, tr("cannot be read"))
            p.end()
            item = self.grid.item(i)
            item.setIcon(QIcon(pm))
            item.setToolTip(str(exc) or type(exc).__name__)
            self._thumb_failed.add(i)

    def thumbnail_failed(self, i: int) -> bool:
        return i in self._thumb_failed

    def show_notice(self, text: str, kind: str = "error") -> None:
        """A line above the grid; the pages already open stay where they are."""
        self._notice_kind = kind
        self.notice.setText(text)
        self.notice.show()

    def clear_notice(self) -> None:
        self._notice_kind = ""
        self.notice.hide()

    def show_message(self, text: str, kind: str = "error") -> None:
        self._message_kind = kind
        self.grid.clear()
        self._ids = []
        self.grid.hide()
        self.message.setText(text)
        self.message.show()

    # ---- queries (used by the window and the tests) ---------------------------------
    def page_count(self) -> int:
        return self.grid.count()

    def page_ids(self) -> "list[str]":
        return list(self._ids)

    def page_labels(self) -> "list[str]":
        return [self.grid.item(i).text() for i in range(self.grid.count())]

    def has_thumbnail(self, i: int) -> bool:
        return i in self._thumb_done

    def message_text(self) -> str:
        """The error currently shown, or "" when there is none."""
        if self._notice_kind == "error":
            return self.notice.text()
        return self.message.text() if self._message_kind == "error" and not self.grid.isVisible() else ""

    def selected_ids(self) -> "list[str]":
        return [self.grid.item(i).data(Qt.UserRole) for i in range(self.grid.count())
                if self.grid.item(i).isSelected()]

    def selection_label(self) -> str:
        n = len(self.selected_ids())
        return tr("{n} selected").format(n=n) if n else ""

    def select_ids(self, ids) -> None:
        self.grid.clearSelection()
        for i in range(self.grid.count()):
            if self.grid.item(i).data(Qt.UserRole) in ids:
                self.grid.item(i).setSelected(True)

    def activate_index(self, i: int) -> None:
        self._activated(self.grid.item(i))

    # ---- internals ---------------------------------------------------------------------
    def _activated(self, item) -> None:
        self.open_page.emit(item.data(Qt.UserRole))

    def _on_selection(self) -> None:
        self.sel_label.setText(self.selection_label())
        n = len(self.selected_ids())
        self.pair_button.setEnabled(n == 2)
        self.apply_button.setEnabled(bool(self._ids))
        self.export_button.setEnabled(bool(self._ids))
        self.selection_changed.emit()
