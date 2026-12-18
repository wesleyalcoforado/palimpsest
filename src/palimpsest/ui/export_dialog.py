"""Export the processed pages to a separate folder; originals are never touched."""
from pathlib import Path

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QRadioButton, QVBoxLayout)

from ..core import project
from ..core.jobs import JobState
from . import icons
from .bridge import JobBridge
from .i18n import tr, tr_error


class ExportDialog(QDialog):
    def __init__(self, session, page_ids, parent=None):
        super().__init__(parent)
        self.session, self.page_ids = session, list(page_ids)
        self._job = None
        self._bridge = JobBridge(self._update, self)
        self.setWindowTitle(tr("Export {n} page(s)").format(n=len(self.page_ids)))
        self.setMinimumWidth(460)
        self.rb_images = QRadioButton(tr("Separate images"))
        self.rb_pdf = QRadioButton(tr("One PDF"))
        self.rb_zip = QRadioButton(tr("One ZIP"))
        self.rb_images.setChecked(True)
        grp = QButtonGroup(self)
        for b in (self.rb_images, self.rb_pdf, self.rb_zip):
            grp.addButton(b)
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems(["png", "jpg", "tif"])
        self.workspace_edit = QLineEdit()
        self.workspace_edit.setPlaceholderText(tr("Folder to export into (not the originals' folder)"))
        browse = QPushButton(icons.icon("folder-open"), " " + tr("Browse…"))
        browse.clicked.connect(self._browse)
        self.export_button = QPushButton(icons.icon("file-alt"), " " + tr("Export"))
        self.export_button.clicked.connect(self.click_export)
        self.cancel_button = QPushButton(tr("Cancel job"))
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self._cancel)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self._message = QLabel("")
        self._message.setWordWrap(True)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)

        kinds = QHBoxLayout()
        for w in (self.rb_images, self.rb_pdf, self.rb_zip, self.fmt_combo):
            kinds.addWidget(w)
        ws = QHBoxLayout()
        ws.addWidget(self.workspace_edit, 1)
        ws.addWidget(browse)
        lay = QVBoxLayout(self)
        lay.addLayout(kinds)
        lay.addLayout(ws)
        lay.addWidget(self.export_button)
        lay.addWidget(self.cancel_button)
        lay.addWidget(self.bar)
        lay.addWidget(self._message)
        lay.addWidget(box)

    def message_text(self) -> str:
        return self._message.text()

    def set_workspace(self, path: str) -> None:
        self.workspace_edit.setText(path)

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Choose the export folder"))
        if d:
            self.set_workspace(d)

    def _kind(self) -> str:
        return "pdf" if self.rb_pdf.isChecked() else "zip" if self.rb_zip.isChecked() else "images"

    def click_export(self) -> None:
        text = self.workspace_edit.text().strip()
        if not text:
            self._message.setText(tr("Choose a folder to export into."))
            return
        ws = Path(text)
        try:
            project.validate_workspace(ws, [self.session.pages[i].source for i in self.page_ids])
        except project.UnsafeWorkspace as e:
            self._message.setText(tr_error(str(e)))
            return
        self._message.setText("")
        self.export_button.setEnabled(False)
        self.cancel_button.show()
        self.bar.setValue(0)
        self.bar.show()
        self._job = self.session.export_pages(self.page_ids, ws, self._kind(),
                                              fmt=self.fmt_combo.currentText(),
                                              on_update=self._bridge)

    def _cancel(self) -> None:
        if self._job:
            self.session.jobs.cancel(self._job)

    def _update(self, st: JobState) -> None:
        self.bar.setValue(int(st.progress * 1000))
        if st.state not in ("done", "error", "cancelled"):
            return
        self.export_button.setEnabled(True)
        self.cancel_button.hide()
        self.bar.hide()
        if st.state == "error":
            self._message.setText(tr("Export failed:") + f" {tr_error(st.error or '')}")
        elif st.state == "cancelled":
            self._message.setText(tr("Cancelled. Nothing was left half-written."))
        else:
            outs = st.result["outputs"]
            text = tr("Exported {n} file(s) to {folder}").format(n=len(outs), folder=Path(outs[0]).parent) if outs else tr("Nothing exported.")
            if len(outs) == 1:
                text = tr("Exported {file}").format(file=outs[0])
            skipped = st.result["skipped_unpaired"]
            if skipped:
                names = ", ".join(self.session.pages[i].label for i in skipped)
                text += "\n" + tr("Show-through not applied, no paired verso:") + f" {names}"
            self._message.setText(text)
