import numpy as np
import pytest

TOL = 5e-3        # scroll positions are whole pixels, so centres differ by up to ~1 px

from palimpsest.ui.compare import CompareView


@pytest.fixture
def cmp(qtbot):
    c = CompareView()
    qtbot.addWidget(c)
    c.resize(900, 500)
    c.show()
    c.set_before(np.full((300, 400), 200, np.uint8), scale=0.5)
    c.set_after(np.full((300, 400), 50, np.uint8))
    qtbot.wait(50)
    return c


def test_default_mode_is_the_divider(cmp):
    assert cmp.mode() == "divider" and cmp.stack.currentWidget() is cmp.v_div


def test_divider_and_side_by_side_share_transform(qtbot, cmp):
    cmp.zoom_by(2.5)
    state = cmp.view_state()
    assert state[0] > 2.0
    cmp.set_mode("divider")
    assert cmp.view_state() == pytest.approx(state, abs=TOL)
    cmp.zoom_by(0.8)
    s2 = cmp.view_state()
    cmp.set_mode("side_by_side")
    assert cmp.view_state() == pytest.approx(s2, abs=TOL)
    assert cmp.before_view_state() == pytest.approx(cmp.after_view_state(), abs=TOL)


def test_fit_resets_zoom(qtbot, cmp):
    cmp.zoom_by(3.0)
    cmp.fit()
    assert cmp.view_state()[0] == pytest.approx(1.0, abs=TOL)


def test_actual_size_maps_one_source_pixel_to_one_screen_pixel(qtbot, cmp):
    cmp.set_mode("side_by_side")
    cmp.actual_size()
    # source_scale 0.5: preview px are 2 source px, so 1 screen px per source px = view scale 2? no: 1/0.5
    assert cmp.before_view_scale() == pytest.approx(1 / 0.5, rel=1e-3)


def test_replacing_the_image_keeps_the_view(qtbot, cmp):
    cmp.zoom_by(2.0)
    state = cmp.view_state()
    cmp.set_after(np.full((600, 800), 80, np.uint8))        # refined, higher resolution
    qtbot.wait(20)
    assert cmp.view_state() == pytest.approx(state, abs=TOL)


def test_divider_fraction_can_be_set_and_is_clamped(cmp):
    cmp.set_mode("divider")
    cmp.set_divider(0.3)
    assert cmp.divider() == pytest.approx(0.3)
    cmp.set_divider(1.7)
    assert cmp.divider() == 1.0


def test_side_by_side_stacks_vertically_when_that_fits_the_image_better(qtbot):
    import numpy as np
    from PySide6.QtWidgets import QBoxLayout
    v = CompareView()
    v.set_mode("side_by_side")
    qtbot.addWidget(v)
    v.resize(1000, 900)
    v.set_before(np.zeros((300, 400, 3), np.uint8))       # landscape image in a squarish area
    v.set_after(np.zeros((300, 400, 3), np.uint8))
    v.show()
    qtbot.waitUntil(lambda: v.side_direction() == QBoxLayout.TopToBottom, timeout=2000)
    v.resize(1600, 500)                                    # wide area: next to each other
    qtbot.waitUntil(lambda: v.side_direction() == QBoxLayout.LeftToRight, timeout=2000)
    assert v.v_before.width() > 500 and v.v_after.width() > 500


def test_view_does_not_creep_while_previews_are_replaced(qtbot):
    """Draft and refined previews alternate on every slider move; each swap used to read the centre
    back from the view (rounded to a scroll step), so a zoomed image slid a little every time."""
    import numpy as np
    c = CompareView()
    qtbot.addWidget(c)
    c.resize(900, 700)
    c.show()
    img = lambda w: np.random.randint(0, 255, (int(w * 0.75), w), np.uint8)
    c.set_before(img(1800))
    c.set_after(img(1800))
    c._sync_all((6.0, 0.31, 0.62))
    for i in range(30):
        c.set_after(img(640 if i % 2 == 0 else 1800))
    rel, cx, cy = c.view_state()
    assert (rel, cx, cy) == (6.0, 0.31, 0.62)
    _, vx, vy = c._active().get_state()
    assert abs(vx - 0.31) < 0.002 and abs(vy - 0.62) < 0.002
