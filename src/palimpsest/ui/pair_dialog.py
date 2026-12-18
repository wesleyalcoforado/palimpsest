"""Pair a page with its other side, align them and show how well it worked."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QPushButton, QSpinBox, QVBoxLayout)

from . import icons, workers
from .i18n import tr, tr_error
from .qimage import to_qimage

SIDES = [("Single sheet", None), ("Left page of a spread", "left"), ("Right page of a spread", "right")]


class PairDialog(QDialog):
    def __init__(self, session, recto_id: str, verso_id: str, parent=None):
        super().__init__(parent)
        self.session, self.recto_id, self.verso_id = session, recto_id, verso_id
        self.setWindowTitle(tr("Pair recto and verso"))
        self.setMinimumWidth(460)
        self.side_combo = QComboBox()
        for label, _ in SIDES:
            self.side_combo.addItem(tr(label))
        self.gutter_spin = QSpinBox()
        self.gutter_spin.setRange(0, 100000)
        self.gutter_spin.setSpecialValueText(tr("auto"))
        self.gutter_spin.setSuffix(" px")
        self.swap_button = QPushButton(tr("⇄ Swap"))
        self.swap_button.setToolTip(tr("Clean the other page instead: exchange recto and verso"))
        self.swap_button.clicked.connect(self._swap)
        self.unpair_button = QPushButton(icons.icon("times"), " " + tr("Remove pairing"))
        self.unpair_button.clicked.connect(self._unpair)
        self._names = QLabel("")
        self._names.setWordWrap(True)
        self._refresh_names()
        self.crop_check = QCheckBox(tr("Crop each sheet to its paper first"))
        self.align_button = QPushButton(icons.icon("focus"), " " + tr("Align"))
        self.align_button.clicked.connect(self._align)
        self._overlay = QLabel("")
        self._overlay.setAlignment(Qt.AlignCenter)
        self._overlay.setMinimumHeight(220)
        self._info = QLabel("")
        self._warning = QLabel("")
        self._warning.setWordWrap(True)
        self._warning.setObjectName("warning")

        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        form = QFormLayout()
        form.addRow(tr("Verso is"), self.side_combo)
        form.addRow(tr("Gutter (spread)"), self.gutter_spin)
        lay = QVBoxLayout(self)
        lay.addWidget(self._names)
        row = QHBoxLayout()
        row.addWidget(self.swap_button)
        row.addWidget(self.unpair_button)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addLayout(form)
        lay.addWidget(self.crop_check)
        lay.addWidget(self.align_button)
        lay.addWidget(self._overlay)
        lay.addWidget(self._info)
        lay.addWidget(self._warning)
        lay.addWidget(box)

    def _label(self, pid: str) -> str:
        return getattr(self.session.pages[pid], "label", pid)

    def _refresh_names(self) -> None:
        self._names.setText(tr("Recto (the page to clean): {name}").format(name=self._label(self.recto_id)) + "\n" +
                            tr("Verso (the other side): {name}").format(name=self._label(self.verso_id)))

    def _swap(self) -> None:
        self.recto_id, self.verso_id = self.verso_id, self.recto_id
        self._refresh_names()

    def _unpair(self) -> None:
        self.session.unpair(self.recto_id)
        self._overlay.clear()
        self._info.setText("")
        self._warning.setText("")
        self._names.setText(self._names.text() + "\n" + tr("Pairing removed."))

    def info_text(self) -> str:
        return self._info.text()

    def warning_text(self) -> str:
        return self._warning.text()

    def _align(self) -> None:
        side = SIDES[self.side_combo.currentIndex()][1]
        gutter = self.gutter_spin.value() or None
        if side is None:
            gutter = None
        crop = self.crop_check.isChecked()
        s, recto, verso = self.session, self.recto_id, self.verso_id

        def job(progress, cancel):
            if crop:
                s.set_crop(recto, s.auto_crop(recto))
                if side is None:
                    s.set_crop(verso, s.auto_crop(verso))
            else:                                  # unticking the box must undo an earlier crop
                s.set_crop(recto, None)
                if side is None:
                    s.set_crop(verso, None)
            return s.pair(recto, verso, side, gutter)

        self.align_button.setEnabled(False)
        self._info.setText("")
        self._warning.setText("")
        self._overlay.setText(tr("Aligning…"))
        workers.run_in_background(job, on_done=self._show, on_error=self._failed, owner=self)

    def _failed(self, exc) -> None:
        self.align_button.setEnabled(True)
        self._overlay.setText("")
        self._warning.setText(tr_error(str(exc)) or type(exc).__name__)

    def _show(self, res) -> None:
        self.align_button.setEnabled(True)
        pm = QPixmap.fromImage(to_qimage(res.overlay))
        self._overlay.setPixmap(pm.scaled(440, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        i = res.info
        self._info.setText(tr("Alignment score {after:.2f} (before {before:.2f}); largest local shift {shift:.0f} px").format(
            after=i.ncc_final, before=i.ncc_before, shift=i.flow_p99_px))
        self._warning.setText(
            tr("Alignment looks doubtful: check the overlay before trusting show-through removal.")
            if i.doubtful else "")
