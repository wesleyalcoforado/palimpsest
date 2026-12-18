import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QBoxLayout

from palimpsest.ui import i18n, prefs
from palimpsest.ui.editor import EditorView


def _ed(qtbot, fake_session, page="id0"):
    fake_session.open("x")
    e = EditorView(fake_session, ["id0", "id1", "id2"], page)
    qtbot.addWidget(e)
    e.resize(1280, 760)
    e.show()
    return e


def test_strip_is_on_the_left_by_default_and_can_move_to_any_side(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    assert e.strip_position() == "left" and e.filmstrip.orientation == "vertical"
    assert e.filmstrip.geometry().right() <= e.compare.geometry().left()
    e.set_strip_position("right")
    assert e.filmstrip.orientation == "vertical"
    assert e.filmstrip.geometry().left() >= e.compare.geometry().right()
    e.set_strip_position("bottom")
    assert e.filmstrip.orientation == "horizontal"
    assert e.filmstrip.geometry().top() >= e.compare.geometry().bottom()
    e.set_strip_position("top")
    assert e.filmstrip.orientation == "horizontal"
    assert e.filmstrip.geometry().bottom() <= e.compare.geometry().top()
    with pytest.raises(ValueError):
        e.set_strip_position("middle")


def test_strip_position_is_remembered_for_the_next_editor(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.set_strip_position("bottom")
    assert _ed(qtbot, fake_session).strip_position() == "bottom"


def test_strip_collapses_in_place_like_the_recipe(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    assert not e.strip_collapsed() and e.filmstrip.list.isVisible()
    e.filmstrip.collapse_button.click()
    assert e.strip_collapsed() and not e.filmstrip.list.isVisible()
    assert e.filmstrip.width() <= 60 and e.filmstrip.geometry().right() <= e.compare.geometry().left()
    again = _ed(qtbot, fake_session)
    assert again.strip_collapsed()                                         # remembered
    again.filmstrip.collapse_button.click()                                # the same button expands
    assert not again.strip_collapsed() and again.filmstrip.list.isVisible()


def test_collapsed_horizontal_strip_is_a_thin_bar_on_its_side(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.set_strip_position("bottom")
    e.set_strip_collapsed(True)
    assert e.filmstrip.height() <= 60 and e.filmstrip.geometry().top() >= e.compare.geometry().bottom()


@pytest.mark.parametrize("pos,zone", [((5, 300), "left"), ((995, 300), "right"),
                                      ((500, 4), "top"), ((500, 596), "bottom"), ((100, 100), "left")])
def test_drop_zone_is_the_nearest_edge(pos, zone):
    from palimpsest.ui.filmstrip import drop_zone
    assert drop_zone(pos[0], pos[1], 1000, 600) == zone


def test_dropping_the_strip_on_a_side_moves_it(qtbot, fake_session):
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDropEvent
    from palimpsest.ui.filmstrip import STRIP_MIME
    e = _ed(qtbot, fake_session)
    ov = e.drop_overlay
    assert not ov.isVisible()
    e.begin_strip_drag()
    assert ov.isVisible() and ov.geometry() == e._middle.rect()
    mime = QMimeData()
    mime.setData(STRIP_MIME, b"1")
    pos = QPointF(ov.width() - 4, ov.height() / 2)
    ev = QDropEvent(pos, Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    ov.dropEvent(ev)
    assert e.strip_position() == "right" and not ov.isVisible()


def test_clicking_a_thumbnail_opens_that_page(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    assert e.filmstrip.page_ids() == ["id0", "id1", "id2"] and e.filmstrip.current_id() == "id0"
    e.filmstrip.select("id2")
    assert e.page_id == "id2" and e.filmstrip.current_id() == "id2"
    e.go_previous()
    assert e.filmstrip.current_id() == "id1"                              # follows the arrows too


def test_filmstrip_shows_every_thumbnail(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    qtbot.waitUntil(lambda: all(e.filmstrip.has_thumbnail(i) for i in range(3)), timeout=3000)


def test_recipe_panel_collapses_to_a_strip_and_back(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    assert e.panel.isVisible() and not e.panel_collapsed()
    e.panel.btn_collapse.click()
    assert e.panel_collapsed() and not e.panel.isVisible() and e.collapsed_strip.isVisible()
    assert e.collapsed_strip.width() <= 60
    again = _ed(qtbot, fake_session)
    assert again.panel_collapsed()                                         # remembered
    again.collapsed_strip.expand_button.click()
    assert not again.panel_collapsed() and again.panel.isVisible()


def test_collapsed_strip_shows_one_badge_per_step(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.panel.add_step("sauvola")
    e.panel.add_step("otsu")
    e.set_panel_collapsed(True)
    assert e.collapsed_strip.badge_count() == 2


def test_rotate_and_mirror_buttons_change_the_page_and_reload_it(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    qtbot.waitUntil(lambda: e.compare.after_array() is not None, timeout=3000)
    fake_session.preview_calls.clear()
    e.btn_rot_cw.click()
    e.btn_rot_ccw.click()
    e.btn_flip_h.click()
    e.btn_flip_v.click()
    assert fake_session.rotations == [("id0", 1), ("id0", -1)]
    assert fake_session.flips == [("id0", "h"), ("id0", "v")]
    qtbot.waitUntil(lambda: len(fake_session.preview_calls) > 0, timeout=3000)


def test_keyboard_shortcuts_rotate_and_mirror(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.setFocus()
    QTest.keyClick(e, Qt.Key_BracketRight)
    QTest.keyClick(e, Qt.Key_BracketLeft)
    QTest.keyClick(e, Qt.Key_H)
    QTest.keyClick(e, Qt.Key_V)
    assert fake_session.rotations == [("id0", 1), ("id0", -1)]
    assert fake_session.flips == [("id0", "h"), ("id0", "v")]


def test_pair_availability_follows_the_page_after_a_transform(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.panel.add_step("showthrough")
    fake_session.pairings["id0"] = object()
    e._load_page()
    sid = e.panel.recipe().steps[0].id
    assert e.panel.param_enabled(sid, "k")
    e.btn_rot_cw.click()                                    # the pairing is dropped by the session
    assert not e.panel.param_enabled(sid, "k")


def test_captions_are_translated_and_live_on_the_views(qtbot, fake_session):
    i18n.set_language("pt")
    e = _ed(qtbot, fake_session)
    assert e.back_button.text().strip() == "Biblioteca"
    assert e.compare.v_before._captions[0][0] == "Original"
    assert e.compare.v_after._captions[0][0] == "Resultado"
    assert e.compare.v_div._captions[1][0] == "Resultado"


def test_status_is_a_floating_note_over_the_image_not_a_bar(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e._say("")
    assert not e.status_label.isVisible()
    e._say("hello")
    assert e.status_label.isVisible() and e.status_text() == "hello"
    assert e.compare.rect().contains(e.status_label.geometry())
    e._say("")
    assert not e.status_label.isVisible()


def test_divider_is_the_default_view_and_side_by_side_is_optional(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    assert e.compare.mode() == "divider" and e.btn_div.isChecked() and not e.btn_side.isChecked()
    e.btn_side.click()
    assert e.compare.mode() == "side_by_side"


def test_zoom_controls_sit_right_next_to_the_rotate_and_mirror_controls(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    x = lambda w: w.mapTo(e, w.rect().topLeft()).x()
    right_of_mirror = x(e.btn_flip_v) + e.btn_flip_v.width()
    assert 0 <= x(e.btn_zoom_out) - right_of_mirror <= 40
    assert x(e.btn_zoom_out) < x(e.btn_fit) < x(e.btn_100) < x(e.btn_zoom_in) < x(e.btn_div) - 60 or \
        x(e.btn_zoom_in) < x(e.btn_side)


def test_strip_thumbnail_follows_the_result_of_the_recipe(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    qtbot.waitUntil(lambda: e.filmstrip.has_thumbnail(0), timeout=3000)
    assert not e.filmstrip.has_result("id0")
    e.panel.add_step("otsu")
    qtbot.waitUntil(lambda: e.filmstrip.has_result("id0"), timeout=4000)
    assert "id0" in fake_session.result_thumbs
    again = _ed(qtbot, fake_session)                                        # a new editor remembers it
    assert again.filmstrip.has_result("id0")


def test_rotating_a_page_drops_its_result_thumbnail_until_the_new_preview(qtbot, fake_session):
    e = _ed(qtbot, fake_session)
    e.panel.add_step("otsu")
    qtbot.waitUntil(lambda: e.filmstrip.has_result("id0"), timeout=4000)
    e.filmstrip.refresh("id0")
    assert not e.filmstrip.has_result("id0")
