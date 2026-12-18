"""One zoomable, pannable image (optionally split before/after by a draggable divider)."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPen
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

MAX_REL_ZOOM = 40.0
CAPTION_RADIUS = 110.0       # px from a caption within which it fades out
CAPTION_OVER_IMAGE = 0.5     # opacity while the pointer is over the document


def caption_opacity(pointer: "QPointF | None", rect: QRectF,
                    radius: float = CAPTION_RADIUS, over: float = CAPTION_OVER_IMAGE) -> float:
    """Captions must not hide the document: 1.0 when the pointer is elsewhere, `over` while it is
    on the image, then fading linearly to 0 as it reaches the caption."""
    if pointer is None:
        return 1.0
    dx = max(rect.left() - pointer.x(), 0.0, pointer.x() - rect.right())
    dy = max(rect.top() - pointer.y(), 0.0, pointer.y() - rect.bottom())
    return over * min(1.0, (dx * dx + dy * dy) ** 0.5 / radius)


class ImageView(QGraphicsView):
    view_changed = Signal()
    divider_changed = Signal(float)

    def __init__(self, mode: str = "single", parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self._primary: "QImage | None" = None
        self._secondary: "QImage | None" = None
        self._mode = mode                       # "single" | "divider"
        self._divider = 0.5
        self._dragging = False
        self._captions: "list[tuple[str, bool, str]]" = []     # (text, accent, 'left'|'right')
        self._pointer: "QPointF | None" = None
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        # Minimalist: no scrollbars (pan by dragging); a stable viewport keeps zoom maths exact.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.view_changed.emit())
        self.verticalScrollBar().valueChanged.connect(lambda _: self.view_changed.emit())

    # ---- content -------------------------------------------------------------------------
    def set_images(self, primary: "QImage | None", secondary: "QImage | None" = None) -> None:
        self._primary, self._secondary = primary, secondary
        if primary is not None:
            self.scene().setSceneRect(QRectF(0, 0, primary.width(), primary.height()))
        self.viewport().update()

    # ---- captions ("Original", "Result"): drawn over the image, fading near the pointer ----------
    def set_captions(self, left: "str | None" = None, right: "str | None" = None,
                     left_accent: bool = False, right_accent: bool = True) -> None:
        self._captions = ([(left, left_accent, "left")] if left else []) + \
                         ([(right, right_accent, "right")] if right else [])
        self.viewport().update()

    def set_pointer(self, pos: "QPointF | None") -> None:
        self._pointer = pos
        self.viewport().update()

    def caption_rects(self) -> "list[QRectF]":
        fm = QFontMetrics(self._caption_font())
        out = []
        for text, _, side in self._captions:
            w, h = fm.horizontalAdvance(text) + 20, fm.height() + 8
            x = 10 if side == "left" else self.viewport().width() - w - 10
            out.append(QRectF(x, 10, w, h))
        return out

    def caption_opacities(self) -> "list[float]":
        return [caption_opacity(self._pointer, r) for r in self.caption_rects()]

    @staticmethod
    def _caption_font() -> QFont:
        f = QFont()
        f.setPointSizeF(10.5)
        f.setBold(True)
        return f

    def _draw_captions(self, p: QPainter) -> None:
        p.save()
        p.resetTransform()
        p.setFont(self._caption_font())
        for (text, accent, _), r, op in zip(self._captions, self.caption_rects(), self.caption_opacities()):
            p.setOpacity(op)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(77, 163, 255) if accent else QColor(0, 0, 0, 170))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(QColor(255, 255, 255))
            p.drawText(r, Qt.AlignCenter, text)
        p.restore()

    def leaveEvent(self, e) -> None:
        self.set_pointer(None)
        super().leaveEvent(e)

    def set_divider(self, frac: float) -> None:
        self._divider = max(0.0, min(1.0, frac))
        self.viewport().update()

    def divider(self) -> float:
        return self._divider

    # ---- view state (normalised so differently sized previews stay in sync) ------------------
    def _scene_size(self):
        r = self.scene().sceneRect()
        return max(r.width(), 1.0), max(r.height(), 1.0)

    def fit_scale(self) -> float:
        w, h = self._scene_size()
        vp = self.viewport()
        return max(1e-6, min(vp.width() / w, vp.height() / h))

    def scale_now(self) -> float:
        return self.transform().m11()

    def get_state(self):
        w, h = self._scene_size()
        c = self.mapToScene(self.viewport().rect().center())
        return (self.scale_now() / self.fit_scale(), c.x() / w, c.y() / h)

    def set_state(self, state) -> None:
        rel, cx, cy = state
        rel = max(1.0 if self._primary is not None else rel, min(MAX_REL_ZOOM, rel)) if rel < 1.0 else min(MAX_REL_ZOOM, rel)
        s = rel * self.fit_scale()
        w, h = self._scene_size()
        self.resetTransform()
        self.scale(s, s)
        self.centerOn(QPointF(cx * w, cy * h))
        self.view_changed.emit()

    def resizeEvent(self, e) -> None:
        keep = self.get_state() if self._primary is not None else None
        super().resizeEvent(e)
        if keep is not None:
            self.set_state(keep if keep[0] > 1.001 else (1.0, 0.5, 0.5))

    def wheelEvent(self, e) -> None:
        if self._primary is None:
            return
        rel = self.scale_now() / self.fit_scale()
        new = max(1.0, min(MAX_REL_ZOOM, rel * 1.15 ** (e.angleDelta().y() / 120)))
        f = new / rel
        if abs(f - 1) > 1e-6:
            self.scale(f, f)
            if new <= 1.001:
                self.set_state((1.0, 0.5, 0.5))
            self.view_changed.emit()
        e.accept()

    # ---- painting ---------------------------------------------------------------------------------
    def drawBackground(self, p: QPainter, rect: QRectF) -> None:
        p.fillRect(rect, self.palette().window())
        if self._primary is None:
            return
        W, H = self._primary.width(), self._primary.height()
        vis = rect.intersected(QRectF(0, 0, W, H))
        if vis.isEmpty():
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform, self.scale_now() < 1.5)
        if self._mode != "divider" or self._secondary is None:
            self._blit(p, self._primary, vis, W, H)
            return
        cut = W * self._divider
        left = QRectF(vis.left(), vis.top(), max(0.0, min(vis.right(), cut) - vis.left()), vis.height())
        right = QRectF(max(vis.left(), cut), vis.top(), max(0.0, vis.right() - max(vis.left(), cut)), vis.height())
        if left.width() > 0:
            self._blit(p, self._primary, left, W, H)
        if right.width() > 0:
            self._blit(p, self._secondary, right, W, H)

    @staticmethod
    def _blit(p, img: QImage, target: QRectF, W: int, H: int) -> None:
        sx, sy = img.width() / W, img.height() / H
        p.drawImage(target, img, QRectF(target.x() * sx, target.y() * sy, target.width() * sx, target.height() * sy))

    def drawForeground(self, p: QPainter, rect: QRectF) -> None:
        if self._primary is not None:
            self._draw_captions(p)
        if self._mode != "divider" or self._primary is None or self._secondary is None:
            return
        x = self.mapFromScene(QPointF(self._primary.width() * self._divider, 0)).x()
        p.save()
        p.resetTransform()
        h = self.viewport().height()
        p.setPen(QPen(QColor(0, 0, 0, 160), 4))
        p.drawLine(x, 0, x, h)
        p.setPen(QPen(QColor(255, 255, 255), 2))
        p.drawLine(x, 0, x, h)
        p.setBrush(QColor(255, 255, 255))
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.drawEllipse(QPointF(x, h / 2), 11, 11)
        p.restore()

    # ---- divider dragging ---------------------------------------------------------------------------
    def _near_divider(self, pos) -> bool:
        if self._mode != "divider" or self._primary is None or self._secondary is None:
            return False
        x = self.mapFromScene(QPointF(self._primary.width() * self._divider, 0)).x()
        return abs(x - pos.x()) <= 12

    def mousePressEvent(self, e) -> None:
        if self._near_divider(e.position().toPoint()):
            self._dragging = True
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        pos = e.position().toPoint()
        self.set_pointer(e.position())
        if self._dragging:
            frac = self.mapToScene(pos).x() / self._scene_size()[0]
            self.set_divider(frac)
            self.divider_changed.emit(self._divider)
            e.accept()
            return
        self.viewport().setCursor(Qt.SizeHorCursor if self._near_divider(pos) else
                                  (Qt.OpenHandCursor if self.scale_now() / self.fit_scale() > 1.001 else Qt.ArrowCursor))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        if self._dragging:
            self._dragging = False
            e.accept()
            return
        super().mouseReleaseEvent(e)
