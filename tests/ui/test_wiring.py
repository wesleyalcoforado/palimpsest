import pytest

from palimpsest.core.recipe import Recipe, Step
from palimpsest.ui.main_window import MainWindow
from palimpsest.ui.recipe_panel import RecipePanel


@pytest.fixture
def win(qtbot, fake_session):
    w = MainWindow(fake_session)
    qtbot.addWidget(w)
    w.show()
    w.open_path("set")
    qtbot.waitUntil(lambda: w.library.page_count() == 3, timeout=5000)
    return w


def test_pair_button_needs_exactly_two_selected(qtbot, win):
    win.library.select_ids(["id0"])
    assert not win.library.pair_button.isEnabled()
    win.library.select_ids(["id0", "id1"])
    assert win.library.pair_button.isEnabled()
    win.library.select_ids(["id0", "id1", "id2"])
    assert not win.library.pair_button.isEnabled()


def test_pair_button_opens_pair_dialog_recto_first(qtbot, win):
    win.library.select_ids(["id2", "id1"])        # row order decides: id1 is the recto
    win.library.pair_button.click()
    assert win.pair_dialog is not None and win.pair_dialog.isVisible()
    assert (win.pair_dialog.recto_id, win.pair_dialog.verso_id) == ("id1", "id2")


def test_editor_weights_needed_opens_weights_dialog(qtbot, win):
    win.show_editor("id0")
    win.editor.weights_needed.emit()
    assert win.weights_dialog is not None and win.weights_dialog.isVisible()


def test_export_and_apply_buttons_open_dialogs(qtbot, win):
    win.library.select_ids(["id1"])
    win.library.export_button.click()
    assert win.export_dialog is not None and win.export_dialog.isVisible()
    win.library.apply_button.click()
    assert win.batch_dialog is not None and win.batch_dialog.isVisible()
    assert win.batch_dialog.rb_selected.isChecked()


def test_about_menu_action_opens_about(qtbot, win):
    win.about_action.trigger()
    assert win.about_dialog is not None and win.about_dialog.isVisible()


def test_showthrough_sliders_disabled_when_page_not_paired(qtbot):
    p = RecipePanel(Recipe([]))
    qtbot.addWidget(p)
    sid = p.add_step("showthrough")
    p.set_pair_available(False)
    assert not p.param_enabled(sid, "k") and not p.param_enabled(sid, "sigma")
    p.set_pair_available(True)
    assert p.param_enabled(sid, "k") and p.param_enabled(sid, "sigma")
    other = p.add_step("sauvola")                      # other filters are never affected
    p.set_pair_available(False)
    assert p.param_enabled(other, "k")


def test_failed_open_keeps_the_current_grid_and_says_why(qtbot, win):
    win.open_path("empty")                       # FakeSession raises EmptySet for this name
    qtbot.waitUntil(lambda: "no images" in win.library.message_text(), timeout=3000)
    assert win.library.page_count() == 3


def test_successful_open_returns_to_the_library(qtbot, win):
    win.show_editor("id0")
    assert win.current_screen() == "editor"
    win.open_path("again")
    qtbot.waitUntil(lambda: win.current_screen() == "library", timeout=3000)


def test_language_switch_rebuilds_the_window_in_portuguese_and_keeps_the_pages(qtbot, win):
    from palimpsest.ui import i18n, prefs
    assert win.library.btn_open.text().strip() == "Open…"
    win.library.select_ids(["id1"])
    win.change_language("pt")
    new = win.successor
    qtbot.addWidget(new)
    assert i18n.language() == "pt" and prefs.get("language") == "pt"
    assert new.library.btn_open.text().strip() == "Abrir…"
    assert new.library.page_count() == 3 and new.windowTitle() == "Palimpsest"
    new.change_language("en")
    assert new.successor.library.btn_open.text().strip() == "Open…"
    qtbot.addWidget(new.successor)


def test_language_switch_returns_to_the_editor_page(qtbot, win):
    win.show_editor("id2")
    win.change_language("pt")
    new = win.successor
    qtbot.addWidget(new)
    assert new.current_screen() == "editor" and new.editor.page_id == "id2"


def test_library_has_no_language_button(qtbot, win):
    assert not hasattr(win.library, "lang_button")


def test_one_open_button_offers_file_or_folder(qtbot, fake_session):
    from palimpsest.ui.library import LibraryView
    lib = LibraryView(fake_session)            # on its own: the window would open a real file dialog
    qtbot.addWidget(lib)
    assert not hasattr(lib, "btn_pdf") and not hasattr(lib, "btn_folder")
    texts = [a.text() for a in lib.open_menu.actions()]
    assert texts == ["Image or PDF…", "Folder of images…"]
    got = []
    lib.open_file_requested.connect(lambda: got.append("file"))
    lib.open_folder_requested.connect(lambda: got.append("folder"))
    lib.open_menu.actions()[0].trigger()
    lib.open_menu.actions()[1].trigger()
    assert got == ["file", "folder"]


def test_dropping_a_file_or_folder_on_the_window_opens_it(qtbot, win, tmp_path):
    from PySide6.QtCore import QMimeData, QPointF, QUrl
    from PySide6.QtGui import QDropEvent
    from PySide6.QtCore import Qt
    target = tmp_path / "scans"
    target.mkdir()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(target))])
    win.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    qtbot.waitUntil(lambda: str(target) in [str(x) for x in win.session.opened], timeout=3000)


def test_preferences_dialog_chooses_the_thumbnail_side(qtbot, win):
    from palimpsest.ui import prefs
    win.show_editor("id0")
    win.preferences_action.trigger()
    dlg = win.preferences_dialog
    qtbot.addWidget(dlg)
    assert dlg.position_combo.currentData() == "left"
    dlg.position_combo.setCurrentIndex(dlg.position_combo.findData("bottom"))
    assert win.editor.strip_position() == "bottom" and prefs.get("strip_pos") == "bottom"


def test_preferences_dialog_chooses_the_language(qtbot, win):
    from palimpsest.ui import i18n
    win.preferences_action.trigger()
    dlg = win.preferences_dialog
    qtbot.addWidget(dlg)
    assert dlg.language_combo.currentData() == "en"
    dlg.language_combo.setCurrentIndex(dlg.language_combo.findData("pt"))
    new = win.successor
    qtbot.addWidget(new)
    assert i18n.language() == "pt" and new.library.btn_open.text().strip() == "Abrir…"
    assert new.preferences_action.text() == "Preferências…"


def _menu(win, title):
    return next(a.menu() for a in win.menuBar().actions() if a.text().replace("&", "") == title)


def _entries(menu):
    return ["-" if a.isSeparator() else a.text() for a in menu.actions()]


def test_file_menu_layout(qtbot, win):
    assert _entries(_menu(win, "File")) == ["Open image or PDF…", "Open folder of images…", "Open recent", "-", "Export…", "-", "Preferences…"]


def test_file_export_follows_the_library_and_exports_the_selection(qtbot, win):
    export = next(a for a in _menu(win, "File").actions() if a.text() == "Export…")
    win.library.select_ids(["id1"])
    export.trigger()
    assert win.export_dialog is not None


def test_edit_and_view_menus_exist_only_in_the_editor(qtbot, win):
    titles = lambda: [a.text().replace("&", "") for a in win.menuBar().actions() if a.isVisible()]
    assert titles() == ["File", "Help"]
    win.show_editor("id0")
    assert titles() == ["File", "Edit", "View", "Help"]
    win.show_library()
    assert titles() == ["File", "Help"]


def test_edit_menu_has_every_image_command_and_runs_it(qtbot, win):
    win.show_editor("id0")
    menu = _menu(win, "Edit")
    assert _entries(menu) == ["Rotate clockwise", "Rotate counter-clockwise", "Mirror left-right",
                              "Mirror top-bottom", "-", "Zoom in", "Zoom out", "Fit to window", "Actual size (100%)"]
    act = {a.text(): a for a in menu.actions()}
    act["Rotate clockwise"].trigger()
    act["Rotate counter-clockwise"].trigger()
    act["Mirror left-right"].trigger()
    act["Mirror top-bottom"].trigger()
    assert win.session.rotations == [("id0", 1), ("id0", -1)]
    assert win.session.flips == [("id0", "h"), ("id0", "v")]
    before = win.editor.compare.view_state()[0]
    act["Zoom in"].trigger()
    assert win.editor.compare.view_state()[0] > before
    act["Fit to window"].trigger()
    assert win.editor.compare.view_state()[0] == pytest.approx(1.0, abs=5e-3)


def test_view_menu_switches_comparison_and_toggles_the_side_bars(qtbot, win):
    win.show_editor("id0")
    menu = _menu(win, "View")
    assert _entries(menu) == ["Divider", "Side by side", "-", "Recipe", "Thumbnails"]
    act = {a.text(): a for a in menu.actions()}
    menu.aboutToShow.emit()
    assert act["Divider"].isChecked() and not act["Side by side"].isChecked()
    assert act["Recipe"].isChecked() and act["Thumbnails"].isChecked()
    act["Side by side"].trigger()
    assert win.editor.compare.mode() == "side_by_side"
    act["Divider"].trigger()
    assert win.editor.compare.mode() == "divider"
    act["Recipe"].trigger()
    assert win.editor.panel_collapsed()
    act["Thumbnails"].trigger()
    assert win.editor.strip_collapsed()
    menu.aboutToShow.emit()
    assert not act["Recipe"].isChecked() and not act["Thumbnails"].isChecked()
    act["Recipe"].trigger()
    act["Thumbnails"].trigger()
    assert not win.editor.panel_collapsed() and not win.editor.strip_collapsed()


def test_shortcuts(qtbot, win):
    win.show_editor("id0")
    keys = {a.text(): a.shortcut().toString() for m in ("Edit", "View") for a in _menu(win, m).actions() if not a.isSeparator()}
    assert keys["Zoom in"] == "+" and keys["Zoom out"] == "-"
    assert keys["Fit to window"] == "0" and keys["Actual size (100%)"] == "1"
    assert (keys["Thumbnails"], keys["Recipe"]) == ("Ctrl+M", "Ctrl+R")
    assert (keys["Divider"], keys["Side by side"]) == ("Ctrl+D", "Ctrl+L")


def test_recent_menu_keeps_the_last_five_existing_items(qtbot, win, tmp_path):
    from palimpsest.ui import prefs, recent
    prefs.set("recent", "[]")
    dirs = [tmp_path / f"d{i}" for i in range(7)]
    for d in dirs:
        d.mkdir()
        recent.add(d)
    dirs[6].rmdir()                                    # gone from disk: not offered
    win._fill_recent_menu()
    assert [a.text() for a in win.recent_menu.actions()] == ["d5", "d4", "d3", "d2"]
    assert recent.start_dir() == str(tmp_path.resolve())   # newest is gone: its parent folder
    f = dirs[5] / "a.png"; f.touch()
    recent.add(f)
    assert recent.start_dir() == str(dirs[5].resolve())
    prefs.set("recent", "[]")


def test_help_menu_layout(qtbot, win):
    assert _entries(_menu(win, "Help")) == ["Palimpsest Help", "-", "Neural weights…", "Check for updates…", "Licenses and credits…", "About Palimpsest"]


def test_help_screen_lists_every_menu_shortcut(qtbot, win):
    from palimpsest.ui import help_dialog
    win.help_action.trigger()
    assert win.help_dialog is not None and win.help_dialog.isVisible()
    used = " ".join(k for _, lines in help_dialog.groups() for _, k in lines)
    missing = [i for i in win.shortcuts if "{%s}" % i not in used]
    assert not missing, missing
    assert all(keys for _, keys in win.help_dialog.rows())      # every placeholder resolved


def test_licenses_action_opens_the_licenses_screen(qtbot, win):
    win.licenses_action.trigger()
    assert win.licenses_dialog is not None and win.licenses_dialog.isVisible()
    win.about_action.trigger()
    win.about_dialog.licenses_button.click()
    assert win.licenses_dialog.isVisible()


def _stub_check(monkeypatch, body):
    from palimpsest.core import update
    calls = []
    monkeypatch.setattr(update, "fetch", lambda url, ver: calls.append(url) or body)
    return calls


def test_manual_update_check_shows_the_new_version_and_records_the_time(qtbot, win, monkeypatch):
    from palimpsest.ui import prefs
    prefs.set("update_last_check", "")
    _stub_check(monkeypatch, '{"tag_name": "v9.0.0", "html_url": "https://github.com/o/r/releases/tag/v9.0.0"}')
    win.update_action.trigger()
    qtbot.waitUntil(lambda: win.update_dialog is not None and win.update_dialog.isVisible(), timeout=5000)
    assert win.update_dialog.download_button is not None and "9.0.0" in win.update_dialog.detail.text()
    assert prefs.get("update_last_check")
    win.update_dialog.skip_button.click()
    assert prefs.get("update_skipped") == "9.0.0"


def test_manual_check_says_when_up_to_date_and_when_it_fails(qtbot, win, monkeypatch):
    import palimpsest
    _stub_check(monkeypatch, '{"tag_name": "v%s", "html_url": "https://github.com/o/r/x"}' % palimpsest.__version__)
    win.update_action.trigger()
    qtbot.waitUntil(lambda: win.update_dialog is not None and win.update_dialog.isVisible(), timeout=5000)
    assert win.update_dialog.ok_button is not None and win.update_dialog.download_button is None
    win.update_dialog.close()
    _stub_check(monkeypatch, None)
    win.update_dialog = None
    win.update_action.trigger()
    qtbot.waitUntil(lambda: win.update_dialog is not None and win.update_dialog.isVisible(), timeout=5000)
    assert win.update_dialog.ok_button is not None


def test_automatic_check_is_silent_unless_there_is_news_and_respects_the_switches(qtbot, win, monkeypatch):
    import time
    from palimpsest.ui import prefs
    calls = _stub_check(monkeypatch, None)                       # offline
    prefs.set("update_auto", False)
    win.start_auto_update_check()
    qtbot.wait(300)
    assert calls == []                                           # switched off
    prefs.set("update_auto", True)
    prefs.set("update_last_check", int(time.time()))
    win.start_auto_update_check()
    qtbot.wait(300)
    assert calls == []                                           # checked less than a day ago
    prefs.set("update_last_check", "")
    win.start_auto_update_check()
    qtbot.waitUntil(lambda: len(calls) == 1, timeout=5000)
    qtbot.wait(200)
    assert win.update_dialog is None                             # failed automatic check: no window
    assert prefs.get("update_last_check") == ""                  # and it is retried next start
    prefs.set("update_auto", True)


def test_preferences_has_the_update_switch(qtbot, win):
    from palimpsest.ui import prefs
    win.open_preferences()
    box = win.preferences_dialog.update_check
    box.setChecked(False)
    assert prefs.get_bool("update_auto", True) is False
    box.setChecked(True)
    assert prefs.get_bool("update_auto", False) is True


def test_store_build_has_no_update_check(qtbot, fake_session, monkeypatch):
    from palimpsest.ui import main_window
    monkeypatch.setattr(main_window.paths, "is_store_build", lambda: True)
    w = MainWindow(fake_session)
    qtbot.addWidget(w)
    calls = []
    monkeypatch.setattr(w, "check_for_updates", lambda manual=False: calls.append(manual))
    w.start_auto_update_check()
    assert calls == []
    assert "Check for updates…" not in _entries(_menu(w, "Help"))
