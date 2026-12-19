"""The new-version window: what the check found, and what the user wants to do about it."""
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from palimpsest.core import update

from .i18n import tr


class UpdateDialog(QDialog):
    skipped = Signal(str)            # the version the user chose to skip

    def __init__(self, notice: update.Notice, current: "tuple[int, int, int]", parent=None):
        super().__init__(parent)
        self.notice = notice
        self.setWindowTitle(tr("Updates"))
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        self.heading = QLabel(alignment=Qt.AlignCenter, wordWrap=True)
        f = self.heading.font(); f.setBold(True); f.setPointSize(f.pointSize() + 3); self.heading.setFont(f)
        self.detail = QLabel(alignment=Qt.AlignCenter, wordWrap=True)
        lay.addWidget(self.heading)
        lay.addWidget(self.detail)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.download_button = self.later_button = self.skip_button = self.ok_button = None
        if notice.kind == "show":
            self.heading.setText(tr("There is a new version of Palimpsest"))
            self.detail.setText(tr("You have {current}; the new one is {new}.").format(
                current=update.fmt(current), new=update.fmt(notice.release.version)))
            self.skip_button = QPushButton(tr("Skip this version"))
            self.later_button = QPushButton(tr("Not now"))
            self.download_button = QPushButton(tr("Download"))
            self.download_button.setProperty("primary", True)
            self.download_button.setDefault(True)
            self.download_button.clicked.connect(self._download)
            self.later_button.clicked.connect(self.reject)
            self.skip_button.clicked.connect(self._skip)
            for b in (self.skip_button, self.later_button, self.download_button):
                buttons.addWidget(b)
        else:
            if notice.kind == "uptodate":
                self.heading.setText(tr("You are on the latest version"))
                self.detail.setText(tr("Version {v}.").format(v=update.fmt(current)))
            else:
                self.heading.setText(tr("Could not check right now"))
                self.detail.setText(tr("Check your internet connection and try again later."))
            self.ok_button = QPushButton(tr("OK"))
            self.ok_button.setDefault(True)
            self.ok_button.clicked.connect(self.accept)
            buttons.addWidget(self.ok_button)
        lay.addSpacing(6)
        lay.addLayout(buttons)

    def _download(self) -> None:
        QDesktopServices.openUrl(QUrl(self.notice.release.url))      # the release page; nothing is installed by us
        self.accept()

    def _skip(self) -> None:
        self.skipped.emit(update.fmt(self.notice.release.version))
        self.reject()
