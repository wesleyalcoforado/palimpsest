"""Open-source licences and credits, on a screen of their own."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from .credits import CITATION, COMPONENTS, licence_text
from .i18n import tr
from .theme import ACCENT

# What each component is used for, by the name used in credits.COMPONENTS.
USES = {
    "PySide6 (Qt for Python)": "Windows and widgets. Used under the LGPL: you may replace the Qt libraries shipped with this app.",
    "OpenCV (opencv-python)": "Image filters, resizing and alignment.",
    "scikit-image": "Sauvola thresholding.",
    "SciPy": "Numerical routines.",
    "NumPy": "Image arrays.",
    "Pillow": "Reading and writing image files.",
    "pypdfium2 / PDFium": "Rendering PDF pages.",
    "platformdirs": "Per-user folders for caches, preferences and weights.",
    "Unicons (Iconscout)": "Interface icons.",
    "DocEnTr (model code and weights)": "The neural filter. Weights are for non-commercial use only, with credit.",
    "PyTorch, einops, vit-pytorch (neural pack)": "Runs the neural filter. Downloaded on demand, only if you use the neural filter.",
}


def _uses(name: str) -> str:
    return tr(USES[name])


class LicensesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Licenses and credits"))
        self.resize(560, 600)

        body = QWidget()
        col = QVBoxLayout(body)
        col.setSpacing(4)
        intro = QLabel(tr("Palimpsest is built on the open-source software below. Thank you to everyone who makes it."),
                       wordWrap=True)
        col.addWidget(intro)
        col.addSpacing(8)
        self._entries: "list[str]" = []
        for name, licence, url in COMPONENTS:
            title = QLabel(f"<b>{name}</b> — {licence}")
            use = QLabel(_uses(name), wordWrap=True)
            link = QLabel(f'<a href="{url}" style="color:{ACCENT}">{url}</a>', openExternalLinks=True,
                          textInteractionFlags=Qt.TextBrowserInteraction)
            for w in (title, use, link):
                col.addWidget(w)
            col.addSpacing(8)
            self._entries.append(name)

        line = QFrame(frameShape=QFrame.HLine)
        col.addWidget(line)
        col.addWidget(QLabel("<b>" + tr("Neural weights") + "</b>"))
        notice = QLabel(licence_text(), wordWrap=True, textInteractionFlags=Qt.TextSelectableByMouse)
        col.addWidget(notice)
        col.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(body)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(scroll)
        lay.addWidget(box)

    def components(self) -> "list[str]":
        return list(self._entries)
