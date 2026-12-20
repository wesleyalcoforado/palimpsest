"""Main window: Library <-> Editor."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QFileDialog, QMainWindow, QStackedWidget

import time

from palimpsest import __version__
from palimpsest.core import paths, update

from . import i18n, prefs, recent, workers
from .i18n import tr, tr_error
from .about import AboutDialog
from .help_dialog import HelpDialog
from .licenses_dialog import LicensesDialog
from .update_dialog import UpdateDialog
from .batch_dialog import BatchDialog
from palimpsest.core.sources import IMAGE_EXT
from .editor import EditorView
from .export_dialog import ExportDialog
from .library import LibraryView
from .pair_dialog import PairDialog
from .prefs_dialog import PreferencesDialog
from .weights_dialog import WeightsDialog


class MainWindow(QMainWindow):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.setWindowTitle("Palimpsest")
        self.setAcceptDrops(True)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.library = LibraryView(session)
        self.stack.addWidget(self.library)
        self.editor: "EditorView | None" = None
        self.successor: "MainWindow | None" = None
        self.pair_dialog = self.weights_dialog = self.export_dialog = None
        self.batch_dialog = self.about_dialog = self.preferences_dialog = None
        self.help_dialog = self.licenses_dialog = self.update_dialog = None

        self.library.open_page.connect(self.show_editor)
        self.library.open_folder_requested.connect(self._choose_folder)
        self.library.open_file_requested.connect(self._choose_file)
        self.library.pair_requested.connect(self._open_pair)
        self.library.apply_requested.connect(self._open_batch)
        self.library.export_requested.connect(self._open_export)

        self._build_menus()

    def _build_menus(self) -> None:
        bar = self.menuBar()

        self.shortcuts: "dict[str, str]" = {}      # action id -> shortcut, read by the Help screen

        def act(text, fn, shortcut=None, checkable=False, id=None):
            a = QAction(text, self, checkable=checkable)
            if shortcut is not None:
                a.setShortcut(shortcut)
                if id:
                    self.shortcuts[id] = QKeySequence(shortcut).toString()
            a.triggered.connect(lambda _=False: fn())
            return a

        file_menu = bar.addMenu(tr("&File"))
        file_menu.addAction(act(tr("Open image or PDF…"), self._choose_file, QKeySequence.Open, id="open"))
        file_menu.addAction(act(tr("Open folder of images…"), self._choose_folder))
        self.recent_menu = file_menu.addMenu(tr("Open recent"))
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        file_menu.addSeparator()
        self.export_action = act(tr("Export…"), self._open_export, "Ctrl+E", id="export")
        file_menu.addAction(self.export_action)
        file_menu.addSeparator()
        self.preferences_action = act(tr("Preferences…"), self.open_preferences, "Ctrl+,", id="preferences")
        file_menu.addAction(self.preferences_action)
        file_menu.aboutToShow.connect(
            lambda: self.export_action.setEnabled(bool(self.library.page_ids())))

        # Edit and View only make sense on an image: they appear with the editor.
        self.edit_menu = bar.addMenu(tr("&Edit"))
        self.edit_actions = [
            act(tr("Rotate clockwise"), lambda: self.editor.rotate(+1), "]", id="rotate_cw"),
            act(tr("Rotate counter-clockwise"), lambda: self.editor.rotate(-1), "[", id="rotate_ccw"),
            act(tr("Mirror left-right"), lambda: self.editor.mirror("h"), "H", id="mirror_h"),
            act(tr("Mirror top-bottom"), lambda: self.editor.mirror("v"), "V", id="mirror_v"),
            None,
            act(tr("Zoom in"), lambda: self.editor.zoom_in(), "+", id="zoom_in"),
            act(tr("Zoom out"), lambda: self.editor.zoom_out(), "-", id="zoom_out"),
            act(tr("Fit to window"), lambda: self.editor.fit_view(), "0", id="fit"),
            act(tr("Actual size (100%)"), lambda: self.editor.actual_size(), "1", id="actual"),
        ]
        for a in self.edit_actions:
            self.edit_menu.addSeparator() if a is None else self.edit_menu.addAction(a)

        self.view_menu = bar.addMenu(tr("&View"))
        self.view_divider = act(tr("Divider"), lambda: self.editor.set_mode("divider"),
                                "Ctrl+D", checkable=True, id="divider")
        self.view_side = act(tr("Side by side"), lambda: self.editor.set_mode("side_by_side"),
                             "Ctrl+L", checkable=True, id="side")
        self.view_recipe = act(tr("Recipe"), lambda: self.editor.set_panel_collapsed(not self.editor.panel_collapsed()),
                               "Ctrl+R", checkable=True, id="recipe")
        self.view_thumbs = act(tr("Thumbnails"),
                               lambda: self.editor.set_strip_collapsed(not self.editor.strip_collapsed()),
                               "Ctrl+M", checkable=True, id="thumbs")
        grp = QActionGroup(self)
        for a in (self.view_divider, self.view_side):
            grp.addAction(a)
            self.view_menu.addAction(a)
        self.view_menu.addSeparator()
        self.view_menu.addAction(self.view_recipe)
        self.view_menu.addAction(self.view_thumbs)
        self.view_menu.aboutToShow.connect(self._sync_view_menu)

        # Help, as in Marginalia: the help screen first, then About and the licences. On macOS Qt
        # moves About to the application menu by itself.
        help_menu = bar.addMenu(tr("&Help"))
        self.help_action = act(tr("Palimpsest Help"), self._open_help, "?", id="help")
        help_menu.addAction(self.help_action)
        help_menu.addSeparator()
        help_menu.addAction(act(tr("Neural weights…"), self.open_weights))
        self.update_action = act(tr("Check for updates…"), lambda: self.check_for_updates(manual=True))
        self.update_action.setMenuRole(QAction.NoRole)
        if not paths.is_store_build():          # the Microsoft Store updates its own package
            help_menu.addAction(self.update_action)
        self.licenses_action = act(tr("Licenses and credits…"), self._open_licenses)
        self.licenses_action.setMenuRole(QAction.NoRole)
        help_menu.addAction(self.licenses_action)
        self.about_action = act(tr("About Palimpsest"), self._open_about)
        self.about_action.setMenuRole(QAction.AboutRole)
        help_menu.addAction(self.about_action)
        self._update_editor_menus()

    def _sync_view_menu(self) -> None:
        ed = self.editor
        if ed is None:
            return
        self.view_divider.setChecked(ed.compare.mode() == "divider")
        self.view_side.setChecked(ed.compare.mode() == "side_by_side")
        self.view_recipe.setChecked(not ed.panel_collapsed())
        self.view_thumbs.setChecked(not ed.strip_collapsed())

    def _update_editor_menus(self) -> None:
        on = self.current_screen() == "editor"
        for menu in (self.edit_menu, self.view_menu):
            menu.menuAction().setVisible(on)
        for a in [x for x in self.edit_actions if x] + [self.view_divider, self.view_side,
                                                         self.view_recipe, self.view_thumbs]:
            a.setEnabled(on)
        if on:
            self._sync_view_menu()

    # ---- opening --------------------------------------------------------------------------
    def _fill_recent_menu(self) -> None:
        self.recent_menu.clear()
        items = recent.existing()
        for p in items:
            a = self.recent_menu.addAction(p.name or str(p))
            a.setToolTip(str(p))
            a.triggered.connect(lambda _=False, p=p: self.open_path(p))
        self.recent_menu.setEnabled(bool(items))

    def _choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Open a folder of images"), recent.start_dir())
        if d:
            self.open_path(d)

    def _choose_file(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_EXT)) + " *.pdf"
        f, _ = QFileDialog.getOpenFileName(self, tr("Open an image or a PDF"), recent.start_dir(),
                                           f"{tr('Images and PDF')} ({exts})")
        if f:
            self.open_path(f)

    # drag a file or a folder onto the window
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            e.acceptProposedAction()
            self.open_path(urls[0])

    def open_path(self, path) -> None:
        if self.library.page_count():
            self.library.show_notice(tr("Opening…"), kind="busy")        # keep the current set visible
        else:
            self.library.show_message(tr("Opening…"), kind="busy")

        def failed(e) -> None:
            text = tr_error(str(e)) or type(e).__name__
            if self.library.page_count():
                self.library.show_notice(text)
            else:
                self.library.show_message(text)

        def opened(pages) -> None:
            recent.add(path)
            self.library.set_pages(pages)
            self.show_library()

        workers.run_in_background(
            lambda progress, cancel: self.session.open(Path(path) if not isinstance(path, Path) else path),
            on_done=opened, on_error=failed, owner=self)

    # ---- language -------------------------------------------------------------------------------
    def change_language(self, lang: str) -> None:
        """Rebuild the window in `lang`; the session (pages, recipes, caches) carries over."""
        i18n.set_language(lang)
        prefs.set("language", lang)
        new = MainWindow(self.session)
        new.setGeometry(self.geometry())
        pages = [self.session.pages[i] for i in getattr(self.session, "order", [])]
        if pages:
            new.library.set_pages(pages)
        page_id = self.editor.page_id if self.current_screen() == "editor" else None
        if page_id:
            new.show_editor(page_id)
        for d in (self.pair_dialog, self.weights_dialog, self.export_dialog, self.batch_dialog, self.about_dialog, self.preferences_dialog,
                  self.help_dialog, self.licenses_dialog, self.update_dialog):
            if d is not None:
                d.close()
        new.show()
        self.successor = new
        self.close()

    def open_preferences(self) -> None:
        dlg = PreferencesDialog(self)
        dlg.language_changed.connect(self.change_language)
        dlg.position_changed.connect(self._set_strip_position)
        self._present("preferences_dialog", dlg)

    def _set_strip_position(self, pos: str) -> None:
        prefs.set("strip_pos", pos)
        if self.editor is not None:
            self.editor.set_strip_position(pos)

    # ---- screens ------------------------------------------------------------------------
    def show_editor(self, page_id: str) -> None:
        if self.editor is not None:
            self.stack.removeWidget(self.editor)
            self.editor.deleteLater()
        self.editor = EditorView(self.session, self.library.page_ids(), page_id)
        self.editor.back_requested.connect(self.show_library)
        self.editor.weights_needed.connect(self.open_weights)
        self.stack.addWidget(self.editor)
        self.stack.setCurrentWidget(self.editor)
        self._update_editor_menus()

    def show_library(self) -> None:
        self.stack.setCurrentWidget(self.library)
        self._update_editor_menus()

    # ---- dialogs (non-modal, one of each) -----------------------------------------------------
    def _present(self, attr: str, dialog) -> None:
        old = getattr(self, attr)
        if old is not None:
            old.close()
            old.deleteLater()
        setattr(self, attr, dialog)
        dialog.show()
        dialog.raise_()

    def open_weights(self) -> None:
        if self.weights_dialog is not None and self.weights_dialog.isVisible():
            self.weights_dialog.raise_()
            return
        self._present("weights_dialog", WeightsDialog(self.session.weights, self))

    def _open_about(self) -> None:
        dlg = AboutDialog(self)
        dlg.licenses_requested.connect(self._open_licenses)
        self._present("about_dialog", dlg)

    # ---- new-version check ---------------------------------------------------------------------
    def check_for_updates(self, manual: bool = False) -> None:
        """Ask GitHub for the latest release in the background. Manual always answers; the automatic one
        (start-up, at most once a day, can be turned off in Preferences) only speaks about a new version."""
        current = update.parse_version(__version__) or (0, 0, 0)
        skipped = update.parse_version(prefs.get("update_skipped", ""))

        def done(result) -> None:
            check, notice = result
            if check.kind != "failed":
                prefs.set("update_last_check", int(time.time()))      # a failed check is retried next start
            if notice.kind != "nothing":
                self._show_update(notice, current)

        workers.run_in_background(lambda progress, cancel: update.run(current, skipped, manual),
                                  on_done=done, pool=workers.IO_POOL, owner=self)

    def start_auto_update_check(self) -> None:
        """Called once by the app at start-up (never from the constructor: tests must not reach the network)."""
        if paths.is_store_build():
            return
        last = prefs.get("update_last_check", "")
        if prefs.get_bool("update_auto", True) and update.due(int(last) if last.isdigit() else None, time.time()):
            self.check_for_updates(manual=False)

    def _show_update(self, notice, current) -> None:
        dlg = UpdateDialog(notice, current, self)
        dlg.skipped.connect(lambda v: prefs.set("update_skipped", v))
        self._present("update_dialog", dlg)

    def _open_help(self) -> None:
        self._present("help_dialog", HelpDialog(self.shortcuts, self))

    def _open_licenses(self) -> None:
        self._present("licenses_dialog", LicensesDialog(self))

    def _open_pair(self) -> None:
        chosen = set(self.library.selected_ids())
        ordered = [i for i in self.library.page_ids() if i in chosen]
        if len(ordered) == 2:
            self._present("pair_dialog", PairDialog(self.session, ordered[0], ordered[1], self))

    def _current_page_id(self) -> "str | None":
        if self.current_screen() == "editor":
            return self.editor.page_id
        sel = self.library.selected_ids()
        return sel[0] if sel else (self.library.page_ids() or [None])[0]

    def _open_batch(self) -> None:
        src = self._current_page_id()
        if src is not None:
            self._present("batch_dialog", BatchDialog(
                self.session, src, self.library.selected_ids(), self.library.page_ids(), self))

    def _open_export(self) -> None:
        if self.current_screen() == "editor":
            ids = [self.editor.page_id]
        else:
            ids = self.library.selected_ids() or self.library.page_ids()
        if ids:
            self._present("export_dialog", ExportDialog(self.session, ids, self))

    def current_screen(self) -> str:
        return "editor" if self.stack.currentWidget() is self.editor and self.editor else "library"

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key_Escape and self.current_screen() == "editor":
            self.show_library()
            return
        super().keyPressEvent(e)
