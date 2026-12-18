import time

import pytest
from PySide6.QtCore import QTimer, Qt, QPoint
from PySide6.QtTest import QTest

from palimpsest.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot, fake_session):
    w = MainWindow(fake_session)
    qtbot.addWidget(w)
    w.show()
    return w


def _open(qtbot, win, name="set"):
    win.open_path(name)
    qtbot.waitUntil(lambda: win.library.page_count() > 0 or bool(win.library.message_text()), timeout=5000)


def test_grid_shows_one_item_per_page(qtbot, win):
    _open(qtbot, win)
    assert win.library.page_count() == 3
    assert win.library.page_labels() == ["p1.png", "p2.png", "p3.png"]


def test_thumbnails_load_in_background(qtbot, win):
    _open(qtbot, win)
    qtbot.waitUntil(lambda: all(win.library.has_thumbnail(i) for i in range(3)), timeout=5000)


def test_multiselect_count(qtbot, win):
    _open(qtbot, win)
    win.library.select_ids(["id0", "id2"])
    assert win.library.selected_ids() == ["id0", "id2"]
    assert win.library.selection_label() == "2 selected"


def test_double_click_emits_open_page(qtbot, win):
    _open(qtbot, win)
    with qtbot.waitSignal(win.library.open_page, timeout=2000) as sig:
        win.library.activate_index(1)
    assert sig.args == ["id1"]


def test_empty_set_shows_message(qtbot, win):
    win.open_path("empty")
    qtbot.waitUntil(lambda: win.library.message_text() != "", timeout=5000)
    assert "no images" in win.library.message_text()
    assert win.library.page_count() == 0


def test_ui_thread_not_blocked_while_open(qtbot, fake_session, tmp_path):
    fake_session.open_delay = 0.6
    w = MainWindow(fake_session)
    qtbot.addWidget(w)
    w.show()
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(time.perf_counter()))
    timer.start(20)
    w.open_path("slow")
    qtbot.wait(400)                       # the slow open() is still running
    timer.stop()
    assert len(ticks) >= 8                # the event loop kept spinning
    qtbot.waitUntil(lambda: w.library.page_count() == 3, timeout=5000)


def test_escape_returns_from_editor_to_library(qtbot, win):
    _open(qtbot, win)
    win.show_editor("id0")
    assert win.current_screen() == "editor"
    QTest.keyClick(win, Qt.Key_Escape)
    assert win.current_screen() == "library"


def test_failed_thumbnail_is_marked_not_left_as_a_silent_placeholder(qtbot, fake_session):
    from palimpsest.ui.library import LibraryView
    fake_session.bad_thumbs = {"id1"}
    lib = LibraryView(fake_session)
    qtbot.addWidget(lib)
    lib.set_pages(fake_session.open("x"))
    qtbot.waitUntil(lambda: lib.has_thumbnail(0) and lib.has_thumbnail(2), timeout=3000)
    qtbot.waitUntil(lambda: lib.thumbnail_failed(1), timeout=3000)
    assert not lib.has_thumbnail(1)
