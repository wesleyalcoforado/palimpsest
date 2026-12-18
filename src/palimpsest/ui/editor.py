"""Editor screen: the page with a before/after view and the recipe panel."""
from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from ..core.recipe import Recipe
from . import workers
from . import icons, prefs
from .compare import CompareView
from .filmstrip import POSITIONS, DropOverlay, Filmstrip
from .i18n import tr, tr_error
from .recipe_panel import RecipePanel
from .scheduler import PreviewScheduler

DRAFT_SIDE = 1200
REFINED_SIDE = 2800
FULL_SIDE = 1_000_000        # larger than any page: the preview is rendered at source resolution


class _NeuralBridge(QObject):
    updated = Signal(object)        # emitted from the job thread, delivered on the UI thread


class EditorView(QWidget):
    back_requested = Signal()
    weights_needed = Signal()

    def __init__(self, session, page_ids: "list[str]", page_id: str, parent=None):
        super().__init__(parent)
        self.session = session
        self.page_ids = list(page_ids)
        self.index = self.page_ids.index(page_id)
        self._load_token = 0
        self._neural_job: "tuple[str, str] | None" = None      # (job id, step id)

        self._strip_pos = prefs.get("strip_pos", "left")
        if self._strip_pos not in POSITIONS:
            self._strip_pos = "left"
        self._strip_collapsed = prefs.get_bool("strip_collapsed", False)

        # ---- top bar ----------------------------------------------------------------------------
        def tool(name, tip, checkable=False):
            b = QToolButton()
            b.setIcon(icons.icon(name))
            b.setToolTip(tip)
            b.setCheckable(checkable)
            return b

        self.back_button = QPushButton(icons.icon("apps"), " " + tr("Library"))
        self.prev_button, self.next_button = tool("angle-left", tr("Previous page")), tool("angle-right", tr("Next page"))
        self.prev_button.clicked.connect(self.go_previous)
        self.next_button.clicked.connect(self.go_next)
        self.back_button.clicked.connect(self.back_requested)
        self.title_label = QLabel("")
        self.title_label.setObjectName("cardTitle")
        self.counter_label = QLabel("")
        self.counter_label.setObjectName("status")

        self.btn_rot_ccw = tool("redo-esquerda", tr("Rotate 90° counter-clockwise  [ "))
        self.btn_rot_cw = tool("redo", tr("Rotate 90° clockwise  ] "))
        self.btn_flip_h = tool("flip-h-alt", tr("Mirror left-right  H"))
        self.btn_flip_v = tool("flip-v-alt", tr("Mirror top-bottom  V"))
        self.btn_rot_ccw.clicked.connect(lambda: self._transform("rotate", -1))
        self.btn_rot_cw.clicked.connect(lambda: self._transform("rotate", +1))
        self.btn_flip_h.clicked.connect(lambda: self._transform("flip", "h"))
        self.btn_flip_v.clicked.connect(lambda: self._transform("flip", "v"))

        self.btn_side = QPushButton(icons.icon("files-landscapes"), " " + tr("Side by side"))
        self.btn_div = QPushButton(icons.icon("compress"), " " + tr("Divider"))
        for b in (self.btn_side, self.btn_div):
            b.setCheckable(True)
        self.btn_div.setChecked(True)
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        grp.addButton(self.btn_side)
        grp.addButton(self.btn_div)
        self.btn_side.clicked.connect(lambda: self.set_mode("side_by_side"))
        self.btn_div.clicked.connect(lambda: self.set_mode("divider"))
        self.btn_zoom_out, self.btn_zoom_in = tool("search-minus", tr("Zoom out")), tool("search-plus", tr("Zoom in"))
        self.btn_fit, self.btn_100 = QPushButton(tr("Fit")), QPushButton("100%")

        self._bar = QWidget()
        self._bar.setObjectName("bar")
        bar = QHBoxLayout(self._bar)
        bar.setContentsMargins(12, 8, 12, 8)
        bar.setSpacing(8)
        for w in (self.back_button, self.prev_button, self.next_button, self.title_label, self.counter_label):
            bar.addWidget(w)
        bar.addSpacing(10)
        for w in (self.btn_rot_ccw, self.btn_rot_cw, self.btn_flip_h, self.btn_flip_v):
            bar.addWidget(w)
        bar.addSpacing(10)
        for w in (self.btn_zoom_out, self.btn_fit, self.btn_100, self.btn_zoom_in):
            bar.addWidget(w)
        bar.addStretch(1)
        for w in (self.btn_div, self.btn_side):
            bar.addWidget(w)

        # ---- centre: thumbnails + image ----------------------------------------------------------------
        self.compare = CompareView()
        self.btn_fit.clicked.connect(self._fit)
        self.btn_100.clicked.connect(self._actual_size)
        self.btn_zoom_in.clicked.connect(lambda: self.compare.zoom_by(1.25))
        self.btn_zoom_out.clicked.connect(lambda: self.compare.zoom_by(1 / 1.25))
        self.compare.setObjectName("canvas")
        self.filmstrip = Filmstrip(session, self.page_ids, self._strip_pos, self._strip_collapsed)
        self.filmstrip.page_selected.connect(self._strip_selected)
        self.filmstrip.collapse_toggled.connect(lambda: self.set_strip_collapsed(not self._strip_collapsed))
        self.filmstrip.drag_started.connect(self.begin_strip_drag)
        self.filmstrip.drag_finished.connect(self.end_strip_drag)
        self._middle = QWidget()
        self._mid = QBoxLayout(QBoxLayout.LeftToRight, self._middle)
        self._mid.setContentsMargins(0, 0, 0, 0)
        self._mid.setSpacing(0)
        self.drop_overlay = DropOverlay(self._middle)
        self.drop_overlay.zone_chosen.connect(self.set_strip_position)

        # ---- right: recipe (collapsible) -----------------------------------------------------------------
        self.panel = RecipePanel(Recipe([]))
        self.panel.recipe_changed.connect(self._on_recipe_changed)
        self.panel.apply_neural.connect(self._apply_neural)
        self.panel.cancel_neural.connect(self._cancel_neural)
        self.panel.collapse_requested.connect(lambda: self.set_panel_collapsed(True))
        self.panel_box = QWidget()
        self.panel_box.setObjectName("sidePanel")
        self.panel_box.setFixedWidth(400)
        pb = QVBoxLayout(self.panel_box)
        pb.setContentsMargins(14, 12, 14, 12)
        pb.addWidget(self.panel)
        self.collapsed_strip = _CollapsedRecipe()
        self.collapsed_strip.expand_button.clicked.connect(lambda: self.set_panel_collapsed(False))

        # ---- status: a floating note over the image, only while there is something to say -------------
        self.status_label = QLabel("", self.compare)
        self.status_label.setObjectName("toast")
        self.status_label.setWordWrap(True)
        self.status_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.status_label.hide()
        self.compare.installEventFilter(self)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._middle, 1)
        body.addWidget(self.panel_box)
        body.addWidget(self.collapsed_strip)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._bar)
        root.addLayout(body, 1)

        self.scheduler = PreviewScheduler(session, DRAFT_SIDE, REFINED_SIDE, parent=self)
        self.scheduler.ready.connect(self._on_preview)
        self.scheduler.failed.connect(self._on_preview_failed)
        self._bridge = _NeuralBridge(self)
        self._bridge.updated.connect(self._on_neural_update)
        self._collapsed = prefs.get_bool("recipe_collapsed", False)
        self._arrange()
        self._apply_collapsed()
        self._load_page()

    # ---- layout preferences --------------------------------------------------------------------------------
    def strip_position(self) -> str:
        return self._strip_pos

    def set_strip_position(self, pos: str) -> None:
        if pos not in POSITIONS:
            raise ValueError(pos)
        self._strip_pos = pos
        prefs.set("strip_pos", pos)
        self._arrange()

    def strip_collapsed(self) -> bool:
        return self._strip_collapsed

    def set_strip_collapsed(self, collapsed: bool) -> None:
        self._strip_collapsed = collapsed
        prefs.set("strip_collapsed", collapsed)
        self._arrange()

    def begin_strip_drag(self) -> None:
        self.drop_overlay.setGeometry(self._middle.rect())
        self.drop_overlay.raise_()
        self.drop_overlay.show()

    def end_strip_drag(self) -> None:
        self.drop_overlay.hide()

    def _arrange(self) -> None:
        pos = self._strip_pos
        for w in (self.filmstrip, self.compare):
            self._mid.removeWidget(w)
        self._mid.setDirection(QBoxLayout.LeftToRight if pos in ("left", "right") else QBoxLayout.TopToBottom)
        if pos in ("left", "top"):
            self._mid.addWidget(self.filmstrip)
            self._mid.addWidget(self.compare, 1)
        else:
            self._mid.addWidget(self.compare, 1)
            self._mid.addWidget(self.filmstrip)
        self.filmstrip.set_placement(pos, self._strip_collapsed)
        self._mid.activate()

    def panel_collapsed(self) -> bool:
        return self._collapsed

    def set_panel_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        prefs.set("recipe_collapsed", collapsed)
        self._apply_collapsed()

    def _apply_collapsed(self) -> None:
        self.panel_box.setVisible(not self._collapsed)
        self.collapsed_strip.setVisible(self._collapsed)
        self.collapsed_strip.set_steps([s.enabled for s in self.panel.recipe().steps])

    def _strip_selected(self, page_id: str) -> None:
        if page_id in self.page_ids and page_id != self.page_id:
            self.index = self.page_ids.index(page_id)
            self._load_page()

    def _transform(self, kind: str, arg) -> None:
        pid = self.page_id
        (self.session.rotate if kind == "rotate" else self.session.flip)(pid, arg)
        self.filmstrip.refresh(pid)
        self._load_page()

    # ---- state ------------------------------------------------------------------------------------
    @property
    def page_id(self) -> str:
        return self.page_ids[self.index]

    def title_text(self) -> str:
        return self.title_label.text()

    def _say(self, text: str) -> None:
        self.status_label.setText(text)
        self._place_toast()

    def _place_toast(self) -> None:
        lab, area = self.status_label, self.compare
        lab.setVisible(bool(lab.text()))
        w = min(max(240, area.width() - 40), 640)
        lab.setFixedWidth(w)
        lab.adjustSize()
        lab.move((area.width() - w) // 2, area.height() - lab.height() - 14)
        lab.raise_()

    def eventFilter(self, obj, event):
        if obj is self.compare and event.type() in (QEvent.Resize, QEvent.Show):
            self._place_toast()
        return super().eventFilter(obj, event)

    def status_text(self) -> str:
        return self.status_label.text()

    def set_mode(self, mode: str) -> None:
        self.compare.set_mode(mode)
        (self.btn_side if mode == "side_by_side" else self.btn_div).setChecked(True)

    # ---- navigation -------------------------------------------------------------------------------
    def go_next(self) -> None:
        if self.index < len(self.page_ids) - 1:
            self.index += 1
            self._load_page()

    def go_previous(self) -> None:
        if self.index > 0:
            self.index -= 1
            self._load_page()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key_Right:
            self.go_next()
        elif e.key() == Qt.Key_Left:
            self.go_previous()
        elif e.key() == Qt.Key_BracketRight:
            self._transform("rotate", +1)
        elif e.key() == Qt.Key_BracketLeft:
            self._transform("rotate", -1)
        elif e.key() == Qt.Key_H:
            self._transform("flip", "h")
        elif e.key() == Qt.Key_V:
            self._transform("flip", "v")
        else:
            super().keyPressEvent(e)

    def _load_page(self) -> None:
        self._load_token += 1
        token, pid = self._load_token, self.page_id
        self.scheduler.stop()
        self._neural_job = None
        label = getattr(self.session.pages[pid], "label", pid) if hasattr(self.session, "pages") and \
            isinstance(self.session.pages, dict) and pid in self.session.pages else self._label_for(pid)
        self.title_label.setText(label)
        self.counter_label.setText(f"{self.index + 1} / {len(self.page_ids)}")
        self.filmstrip.set_current(pid)
        self.compare.clear()
        self._say("")
        self.panel.set_recipe(self.session.recipe_for(pid))
        self.panel.set_pair_available(pid in getattr(self.session, "pairings", {}))
        self.collapsed_strip.set_steps([st.enabled for st in self.panel.recipe().steps])
        self.scheduler.refined_side = REFINED_SIDE
        for side in (DRAFT_SIDE, REFINED_SIDE):
            workers.run_in_background(
                lambda progress, cancel, s=side: self.session.preview(pid, Recipe([]), s),
                on_done=lambda res, t=token: self._on_original(res, t),
                on_error=lambda exc, t=token: self._show_error(exc, t), priority=1, owner=self)
        self.scheduler.request(pid, self.panel.recipe())

    def _label_for(self, pid: str) -> str:
        pages = self.session.pages
        for p in (pages.values() if isinstance(pages, dict) else pages):
            if p.id == pid:
                return p.label
        return pid

    def _on_original(self, res, token: int) -> None:
        if token == self._load_token:
            self.compare.set_before(res.image, res.scale)

    def _show_error(self, exc, token: "int | None" = None) -> None:
        if token is None or token == self._load_token:
            self._say(tr("Could not render this page:") + f" {tr_error(str(exc)) or type(exc).__name__}")

    def _on_preview_failed(self, exc) -> None:
        self._show_error(exc)

    # ---- zoom -------------------------------------------------------------------------------------------
    # ---- commands (menus, buttons and keys all come here) ----------------------------------------------
    def rotate(self, turns: int) -> None:
        self._transform("rotate", turns)

    def mirror(self, axis: str) -> None:
        self._transform("flip", axis)

    def zoom_in(self) -> None:
        self.compare.zoom_by(1.25)

    def zoom_out(self) -> None:
        self.compare.zoom_by(1 / 1.25)

    def fit_view(self) -> None:
        self._fit()

    def actual_size(self) -> None:
        self._actual_size()

    def _fit(self) -> None:
        self.scheduler.refined_side = REFINED_SIDE
        self.compare.fit()

    def _actual_size(self) -> None:
        """100% must mean real pixels: render both images at source resolution first."""
        token, pid, recipe = self._load_token, self.page_id, self.panel.recipe()
        self.scheduler.refined_side = FULL_SIDE            # later renders stay full size
        self._say(tr("Rendering at full resolution…"))
        got = {}

        def arrived(key, res):
            if token != self._load_token:
                return
            got[key] = res
            if len(got) == 2:
                self._say("")
                self.compare.set_before(got["before"].image, got["before"].scale)
                self.compare.set_after(got["after"].image)
                self.compare.actual_size()

        for key, r in (("before", Recipe([])), ("after", recipe)):
            workers.run_in_background(
                lambda progress, cancel, r=r: self.session.preview(pid, r, FULL_SIDE),
                on_done=lambda res, k=key: arrived(k, res),
                on_error=lambda exc, t=token: self._show_error(exc, t), priority=1, owner=self)

    # ---- previews -----------------------------------------------------------------------------------
    def _on_recipe_changed(self, recipe: Recipe) -> None:
        self.collapsed_strip.set_steps([st.enabled for st in recipe.steps])
        self.session.set_recipe(self.page_id, recipe)
        self.scheduler.request(self.page_id, recipe)

    def _on_preview(self, res, size: int) -> None:
        self.compare.set_after(res.image)
        self.filmstrip.set_result(self.page_id, res.image)
        msgs = []
        if res.pending_neural:
            msgs.append(tr("Press Apply on the neural filter to see its result."))
        if getattr(res, "pair_missing", False):
            msgs.append(tr("Show-through removal needs a recto/verso pair for this page."))
        self._say(" ".join(msgs))

    # ---- neural -------------------------------------------------------------------------------------
    def _apply_neural(self, step_id: str) -> None:
        self.panel.set_neural_state(step_id, "running", 0.0)
        job = self.session.run_neural(self.page_id, self.panel.recipe(), step_id,
                                      on_update=self._bridge.updated.emit)
        self._neural_job = (job, step_id)

    def _cancel_neural(self) -> None:
        if self._neural_job:
            self.session.jobs.cancel(self._neural_job[0])

    def _on_neural_update(self, st) -> None:
        if not self._neural_job or st.id != self._neural_job[0]:
            return
        step_id = self._neural_job[1]
        if st.state in ("queued", "running"):
            self.panel.set_neural_state(step_id, "running", st.progress)
        elif st.state == "done":
            self.panel.set_neural_state(step_id, "done", 1.0, tr("Applied."))
            self._neural_job = None
            self.scheduler.request(self.page_id, self.panel.recipe())
        elif st.state == "cancelled":
            self.panel.set_neural_state(step_id, "idle", 0.0, tr("Cancelled."))
            self._neural_job = None
        else:
            msg = st.error or "Failed."
            self.panel.set_neural_state(step_id, "error", 0.0, tr_error(msg))
            self._neural_job = None
            if "weights" in msg.lower():
                self.weights_needed.emit()


class _VerticalText(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._text = text
        self.setFixedSize(26, 90)

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.setPen(QColor("#8a8c94"))
        p.translate(self.width() / 2 + 5, 0)
        p.rotate(90)
        p.drawText(QRectF(0, 0, self.height(), 14), Qt.AlignLeft, self._text)


class _CollapsedRecipe(QWidget):
    """The recipe folded into a thin strip: expand button and one badge per filter."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidePanel")
        self.setFixedWidth(52)
        self.expand_button = QToolButton()
        self.expand_button.setIcon(icons.icon("angle-double-left"))
        self.expand_button.setToolTip(tr("Expand the recipe"))
        self.expand_button.setAutoRaise(True)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(8, 10, 8, 10)
        self._lay.setSpacing(10)
        self._lay.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self._lay.addWidget(self.expand_button, 0, Qt.AlignHCenter)
        self._lay.addWidget(_VerticalText(tr("Recipe")), 0, Qt.AlignHCenter)
        self._badges: "list[QLabel]" = []

    def set_steps(self, enabled_flags) -> None:
        for b in self._badges:
            b.hide()
            b.setParent(None)
            b.deleteLater()
        self._badges = []
        for n, on in enumerate(enabled_flags, 1):
            b = QLabel(str(n))
            b.setObjectName("badge")
            b.setFixedSize(26, 26)
            b.setAlignment(Qt.AlignCenter)
            if not on:
                b.setStyleSheet("background:#55565e;")
            self._lay.addWidget(b, 0, Qt.AlignHCenter)
            self._badges.append(b)

    def badge_count(self) -> int:
        return len(self._badges)
