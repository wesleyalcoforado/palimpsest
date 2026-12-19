"""Unicons (uil) line icons, tinted at load time. Apache-2.0, see assets/icons/LICENSE-unicons.txt."""
import re
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).parent / "assets" / "icons"
DEFAULT = "#e6e7ea"
DISABLED = "#6b6d75"


@lru_cache(maxsize=None)
def _pixmap(name: str, color: str, size: int) -> QPixmap:
    f = ASSETS / f"{name}.svg"
    if not f.is_file():
        raise FileNotFoundError(f"icon {name!r} not found in {ASSETS}")
    svg = re.sub(r"currentColor", color, f.read_text(encoding="utf-8"))
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    renderer.render(p)
    p.end()
    return QPixmap.fromImage(img)


def icon(name: str, color: str = DEFAULT, size: int = 64) -> QIcon:
    """A QIcon with normal and dimmed (disabled) states; rendered large, Qt scales it down."""
    ic = QIcon()
    ic.addPixmap(_pixmap(name, color, size), QIcon.Normal)
    ic.addPixmap(_pixmap(name, DISABLED, size), QIcon.Disabled)
    return ic
