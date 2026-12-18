"""Licence acknowledgement and download/import of the neural weights."""
from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout)

from ..core import weights as core_weights
from . import workers
from .credits import licence_text
from .i18n import tr, tr_error


class WeightsDialog(QDialog):
    def __init__(self, weights, parent=None):
        super().__init__(parent)
        self.weights = weights
        self._handle = None
        self.setWindowTitle(tr("Neural filter weights"))
        self.setMinimumWidth(520)

        self._licence = QPlainTextEdit(licence_text())
        self._licence.setReadOnly(True)
        self._licence.setMinimumHeight(190)

        self.ack_checkbox = QCheckBox(tr("I have read the licence and will use these weights for non-commercial purposes only"))
        self.ack_checkbox.setChecked(weights.acknowledged())
        self.ack_checkbox.toggled.connect(self._refresh)

        self.download_button = QPushButton(tr("Acknowledge and download"))
        self.cancel_button = QPushButton(tr("Cancel"))
        self.cancel_button.hide()
        self.import_button = QPushButton(tr("Import file…"))
        self.download_button.clicked.connect(self._download)
        self.cancel_button.clicked.connect(self._cancel)
        self.import_button.clicked.connect(self._choose_import)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self._status = QLabel("")
        self._status.setWordWrap(True)

        row = QHBoxLayout()
        row.addWidget(self.download_button)
        row.addWidget(self.cancel_button)
        row.addWidget(self.import_button)
        lay = QVBoxLayout(self)
        for w in (self._licence, self.ack_checkbox):
            lay.addWidget(w)
        lay.addLayout(row)
        lay.addWidget(self.bar)
        lay.addWidget(self._status)
        self._refresh()

    # ---- queries --------------------------------------------------------------------
    def licence_text(self) -> str:
        return self._licence.toPlainText()

    def status_text(self) -> str:
        return self._status.text()

    # ---- actions -----------------------------------------------------------------------
    def _busy(self) -> bool:
        return self._handle is not None and not self._handle.finished

    def _refresh(self, *_) -> None:
        busy = self._busy()
        self.download_button.setEnabled(self.ack_checkbox.isChecked() and not busy)
        self.import_button.setEnabled(not busy)
        self.cancel_button.setVisible(busy)
        self.bar.setVisible(busy)

    def _set_status(self, text: str) -> None:
        self._status.setText(text)

    def _download(self) -> None:
        if not self.ack_checkbox.isChecked():
            return
        if not self.weights.acknowledged():
            self.weights.acknowledge()
        names = [core_weights.FILENAME]
        w = self.weights

        def job(progress, cancel):
            # frozen builds also need the pack (torch & co.); one click fetches both
            steps = []
            if w.pack_status() != "ready":
                steps.append(lambda p: w.download_pack(p, cancel))
            steps += [lambda p, n=n: w.download(n, p, cancel) for n in names if w.status(n) != "ready"]
            for i, step in enumerate(steps):
                step(lambda f, i=i: progress((i + f) / len(steps)))
            return names

        self._set_status(tr("Looking up the download address…"))
        self.bar.setValue(0)
        self._handle = workers.run_in_background(
            job, on_done=self._finished, on_error=self._failed,
            on_progress=self._on_progress,
            pool=workers.IO_POOL, owner=self)
        self._refresh()

    def _on_progress(self, f: float) -> None:
        self.bar.setValue(int(f * 1000))
        if self._status.text() != tr("Downloading…"):
            self._set_status(tr("Downloading…"))

    def _cancel(self) -> None:
        if self._handle is not None:
            self._handle.cancel()
        self._set_status(tr("Cancelled."))
        self._handle.finished = True
        self._refresh()

    def _finished(self, names) -> None:
        self._set_status(tr("Neural weights ready."))
        self._refresh()

    def _failed(self, exc) -> None:
        if isinstance(exc, core_weights.Cancelled):
            self._set_status(tr("Cancelled."))
        else:
            self._set_status(tr_error(str(exc)) or type(exc).__name__)
        self._refresh()

    def _choose_import(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, tr("Import the weights file"), "", "Weights (*.pt)")
        if f:
            self.import_from(Path(f))

    def import_from(self, path: Path) -> None:
        name = core_weights.FILENAME
        w = self.weights
        self._set_status(tr("Importing…"))
        self._handle = workers.run_in_background(
            lambda progress, cancel: w.import_file(name, Path(path)),
            on_done=lambda _: self._finished([name]), on_error=self._failed,
            pool=workers.IO_POOL, owner=self)
        self._refresh()
