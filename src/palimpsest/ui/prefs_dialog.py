"""Preferences: language and where the page thumbnails sit."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QLabel

from palimpsest.core import paths

from . import i18n, prefs
from .i18n import tr


class PreferencesDialog(QDialog):
    language_changed = Signal(str)
    position_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Preferences"))
        self.language_combo = QComboBox()
        for code, name in (("pt", "Português"), ("en", "English")):
            self.language_combo.addItem(name, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(i18n.language()))
        self.position_combo = QComboBox()
        for code, name in (("left", tr("Left")), ("right", tr("Right")),
                           ("top", tr("Top")), ("bottom", tr("Bottom"))):
            self.position_combo.addItem(name, code)
        self.position_combo.setCurrentIndex(max(0, self.position_combo.findData(prefs.get("strip_pos", "left"))))
        form = QFormLayout(self)
        form.setContentsMargins(20, 18, 20, 18)
        form.setVerticalSpacing(12)
        form.addRow(tr("Language"), self.language_combo)
        form.addRow(tr("Thumbnail bar position"), self.position_combo)
        self.update_check = QCheckBox(tr("Notify about new versions on start-up"))
        self.update_check.setChecked(prefs.get_bool("update_auto", True))
        self.update_check.toggled.connect(lambda on: prefs.set("update_auto", on))
        hint = QLabel(tr("The app asks GitHub at most once a day. Nothing of yours is sent. "
                         "In Help, \"Check for updates\" works even when this is off."), wordWrap=True)
        hint.setEnabled(False)
        if not paths.is_store_build():
            form.addRow(self.update_check)
            form.addRow(hint)
        self.language_combo.currentIndexChanged.connect(lambda _=0: self.language_changed.emit(self.language_combo.currentData()))
        self.position_combo.currentIndexChanged.connect(lambda _=0: self.position_changed.emit(self.position_combo.currentData()))
