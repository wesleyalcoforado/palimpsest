import numpy as np
import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage

from palimpsest.ui.image_view import ImageView, caption_opacity

RECT = QRectF(10, 10, 80, 24)


def test_label_is_fully_visible_when_the_pointer_is_outside_the_view():
    assert caption_opacity(None, RECT) == 1.0


def test_label_is_half_transparent_while_over_the_document_far_from_it():
    assert caption_opacity(QPointF(600, 400), RECT) == pytest.approx(0.5)


def test_label_fades_to_nothing_as_the_pointer_reaches_it():
    far = caption_opacity(QPointF(200, 22), RECT)          # 110 px from the right edge
    mid = caption_opacity(QPointF(145, 22), RECT)          # 55 px away
    near = caption_opacity(QPointF(95, 22), RECT)          # 5 px away
    on = caption_opacity(QPointF(50, 20), RECT)            # on the label
    assert far == pytest.approx(0.5) and 0 < near < mid < far and on == 0.0
    assert mid == pytest.approx(0.25)


def test_view_reports_the_opacity_for_the_current_pointer(qtbot):
    v = ImageView()
    qtbot.addWidget(v)
    v.resize(400, 300)
    v.show()
    v.set_images(QImage(np.zeros((30, 40, 3), np.uint8).data, 40, 30, 120, QImage.Format_RGB888).copy())
    v.set_captions("Original")
    assert v.caption_opacities() == [1.0]                          # pointer not in the view
    v.set_pointer(QPointF(390, 290))
    assert v.caption_opacities()[0] == pytest.approx(0.5)
    r = v.caption_rects()[0]
    v.set_pointer(r.center())
    assert v.caption_opacities() == [0.0]
    v.set_pointer(None)
    assert v.caption_opacities() == [1.0]


def test_divider_view_has_two_captions_left_and_right(qtbot):
    v = ImageView("divider")
    qtbot.addWidget(v)
    v.resize(400, 300)
    v.set_captions("Original", "Result")
    left, right = v.caption_rects()
    assert left.left() < 20 and right.right() > 380
