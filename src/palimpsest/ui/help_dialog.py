"""Help screen: every command and shortcut, by topic. Shortcuts named `{id}` are read from the
menu actions, so the screen cannot drift from what the menus really do."""
import re

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QGridLayout, QLabel, QScrollArea,
                               QVBoxLayout, QWidget)

from .i18n import tr


def groups() -> "list[tuple[str, list[tuple[str, str]]]]":
    """(topic, [(what it does, keys)]). Keys: `{id}` is a menu action's shortcut, anything else is literal."""
    return [
        (tr("Files"), [
            (tr("Open an image or a PDF"), "{open}"),
            (tr("Export"), "{export}"),
            (tr("Preferences"), "{preferences}"),
            (tr("Back to the library"), "Esc"),
        ]),
        (tr("Pages and image"), [
            (tr("Previous / next page"), "← →"),
            (tr("Rotate clockwise / counter-clockwise"), "{rotate_cw} {rotate_ccw}"),
            (tr("Mirror left-right / top-bottom"), "{mirror_h} {mirror_v}"),
            (tr("Zoom in / out"), "{zoom_in} {zoom_out}"),
            (tr("Fit to window / actual size"), "{fit} {actual}"),
            (tr("Move the image"), tr("drag")),
        ]),
        (tr("Comparison and panels"), [
            (tr("Divider"), "{divider}"),
            (tr("Side by side"), "{side}"),
            (tr("Show or hide the recipe"), "{recipe}"),
            (tr("Show or hide the thumbnails"), "{thumbs}"),
        ]),
        (tr("Help"), [
            (tr("This help"), "{help}"),
        ]),
    ]


def resolve(keys: str, shortcuts: "dict[str, str]") -> str:
    return re.sub(r"\{([a-z_]+)\}", lambda m: shortcuts.get(m.group(1), ""), keys).strip()


def native(shortcut: str) -> str:
    """The shortcut as the platform writes it (⌘O on macOS, Ctrl+O elsewhere)."""
    return QKeySequence(shortcut).toString(QKeySequence.NativeText)


class HelpDialog(QDialog):
    def __init__(self, shortcuts: "dict[str, str]", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Help"))
        self.resize(520, 560)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(6)
        self._rows: "list[tuple[str, str]]" = []
        r = 0
        for title, lines in groups():
            head = QLabel(f"<b>{title}</b>")
            grid.addWidget(head, r, 0, 1, 2)
            r += 1
            for what, keys in lines:
                shown = resolve(keys, {k: native(v) for k, v in shortcuts.items()})
                grid.addWidget(QLabel(what, wordWrap=True), r, 0)
                grid.addWidget(QLabel(shown), r, 1)
                self._rows.append((what, shown))
                r += 1
            grid.setRowMinimumHeight(r, 10)
            r += 1
        grid.setColumnStretch(0, 1)
        grid.setRowStretch(r, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(body)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(scroll)
        lay.addWidget(box)

    def rows(self) -> "list[tuple[str, str]]":
        return list(self._rows)
