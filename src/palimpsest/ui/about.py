"""The About window: icon, name, version, who made it. Licences and credits have their own screen."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from palimpsest import __version__

from .i18n import tr
from .theme import ACCENT

AUTHOR = "Wesley Alcoforado"
YEAR = 2026
SITE = "https://www.genealogiadoceara.net"
SITE_NAME = "Genealogia do Ceará"
ICON = Path(__file__).parent / "assets" / "app_icon.png"


class AboutDialog(QDialog):
    licenses_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("About Palimpsest"))
        self.setFixedWidth(360)

        icon = QLabel(alignment=Qt.AlignCenter)
        icon.setPixmap(QPixmap(str(ICON)).scaled(96, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        name = QLabel("Palimpsest", alignment=Qt.AlignCenter)
        f = name.font(); f.setPointSize(f.pointSize() + 8); f.setBold(True); name.setFont(f)
        version = QLabel(tr("Version {v}").format(v=__version__), alignment=Qt.AlignCenter)
        desc = QLabel(tr("Compare image-cleanup filters on scanned and photographed pages."),
                      alignment=Qt.AlignCenter, wordWrap=True)
        by = QLabel(tr("Developed by {name}").format(name=AUTHOR), alignment=Qt.AlignCenter)
        right = QLabel(tr("© {year} {name}. Apache-2.0 licence.").format(year=YEAR, name=AUTHOR),
                       alignment=Qt.AlignCenter, wordWrap=True)
        self.site_label = QLabel(f'<a href="{SITE}" style="color:{ACCENT}">{SITE_NAME}</a>',
                                 alignment=Qt.AlignCenter, openExternalLinks=True,
                                 textInteractionFlags=Qt.TextBrowserInteraction)
        self.site_label.setToolTip(SITE)
        self.licenses_button = QPushButton(tr("Licenses and credits…"))
        self.licenses_button.clicked.connect(self.licenses_requested)

        lay = QVBoxLayout(self)
        lay.setSpacing(6)
        for w in (icon, name, version, desc):
            lay.addWidget(w)
        lay.addSpacing(10)
        lay.addWidget(by)
        lay.addWidget(self.site_label)
        lay.addWidget(self.licenses_button, alignment=Qt.AlignCenter)
        lay.addSpacing(6)
        lay.addWidget(right)
        self._texts = [w.text() for w in (name, version, desc, by, right)]

    def text(self) -> str:
        return "\n".join(self._texts)
