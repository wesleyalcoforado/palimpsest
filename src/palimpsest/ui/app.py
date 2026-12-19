"""Application entry point."""
import multiprocessing
import sys

from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import i18n, macos, prefs, theme
from .main_window import MainWindow


def main(argv=None) -> int:
    multiprocessing.freeze_support()          # required for the neural worker in frozen builds
    argv = list(sys.argv if argv is None else argv)
    macos.set_app_name("Palimpsest")           # menu bar title on macOS (otherwise "Python")
    app = QApplication(argv)
    app.setApplicationName("Palimpsest")
    macos.set_display_name("Palimpsest")        # Dock label ("python3" when run from source)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "app_icon.png")))
    saved = prefs.get("language", "pt")
    i18n.set_language(saved if saved in i18n.LANGUAGES else "pt")
    theme.apply(app)
    from palimpsest.core.session import Session
    from palimpsest.core import paths
    # Frozen builds ship without torch; the neural pack is searched in the user data folder.
    session = Session(pack_dir=paths.neural_pack_dir() if getattr(sys, "frozen", False) else None)
    win = MainWindow(session)
    win.resize(1280, 840)
    win.show()
    win.start_auto_update_check()
    if len(argv) > 1:
        win.open_path(argv[1])
    code = app.exec()
    session.close()
    return code
