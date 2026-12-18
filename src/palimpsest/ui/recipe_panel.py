"""Right-hand panel: the ordered list of filters with their controls."""
import uuid

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QSizePolicy, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QMenu,
                               QProgressBar, QPushButton, QScrollArea, QSlider, QToolButton,
                               QVBoxLayout, QWidget)

from ..core import filters
from ..core.recipe import Recipe, Step
from . import icons
from . import param_specs as ps
from .i18n import tr


def _slider_pos(spec: ps.ParamSpec, value: float) -> int:
    return int(round((value - spec.minimum) / spec.step))


def _slider_max(spec: ps.ParamSpec) -> int:
    return int(round((spec.maximum - spec.minimum) / spec.step))


def _fmt(spec: ps.ParamSpec, value: float) -> str:
    return str(int(round(value))) if spec.integer else f"{value:.2f}".rstrip("0").rstrip(".")


class _Card(QFrame):
    """One filter step. Rebuilt whenever the list structure changes."""

    def __init__(self, panel: "RecipePanel", step: Step):
        super().__init__()
        self.panel, self.step_id, self.kind = panel, step.id, step.kind
        self.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(self)
        head = QHBoxLayout()
        head.setSpacing(2)
        badge = QLabel("")
        badge.setObjectName("badge")
        badge.setFixedSize(20, 20)
        badge.setAlignment(Qt.AlignCenter)
        self.badge = badge
        self.enable = QToolButton()                 # the "eye": switches the step on and off
        self.enable.setCheckable(True)
        self.enable.setChecked(step.enabled)
        self.enable.setAutoRaise(True)
        self.enable.setFixedSize(28, 28)
        self.enable.setToolTip(tr("Turn this filter on or off"))
        self.title = QLabel(tr(ps.KIND_LABELS.get(step.kind, step.kind)))
        self.title.setObjectName("cardTitle")
        self.title.setMinimumWidth(0)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.setToolTip(self.title.text())
        self._refresh_eye(step.enabled)
        self.enable.toggled.connect(lambda on: (self._refresh_eye(on), panel.set_enabled(step.id, on)))
        up, down, rm = QToolButton(), QToolButton(), QToolButton()
        for b, name, tip, fn in ((up, "angle-up", "Move up", lambda: panel.move_step(step.id, -1)),
                                 (down, "angle-down", "Move down", lambda: panel.move_step(step.id, +1)),
                                 (rm, "trash-alt", "Remove filter", lambda: panel.remove_step(step.id))):
            b.setIcon(icons.icon(name))
            b.setToolTip(tr(tip))
            b.setAutoRaise(True)
            b.setFixedSize(28, 28)
            b.clicked.connect(fn)
        head.addWidget(badge)
        head.addWidget(self.title, 1)
        head.addWidget(self.enable)
        for b in (up, down, rm):
            head.addWidget(b)
        lay.addLayout(head)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.setGraphicsEffect(shadow)
        self.setObjectName("card")

        self.sliders: "dict[str, tuple[QSlider, QLabel]]" = {}
        for spec in ps.SPECS.get(step.kind, []):
            row = QHBoxLayout()
            lab = QLabel(tr(spec.label))
            lab.setFixedWidth(100)
            lab.setMaximumWidth(110)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, _slider_max(spec))
            sl.setValue(_slider_pos(spec, step.params.get(spec.name, spec.minimum)))
            val = QLabel(_fmt(spec, step.params.get(spec.name, spec.minimum)))
            val.setMinimumWidth(30)
            sl.valueChanged.connect(
                lambda i, s=spec: panel.set_param(step.id, s.name, s.minimum + i * s.step))
            row.addWidget(lab)
            row.addWidget(sl, 1)
            row.addWidget(val)
            lay.addLayout(row)
            self.sliders[spec.name] = (sl, val)

        self.apply_pair_state(panel._pair_available)
        self.neural_box = None
        if step.kind == "docentr":
            self.btn_apply = QPushButton(icons.icon("paint-tool"), " " + tr("Apply"))
            self.btn_apply.setProperty("primary", True)
            self.btn_apply.clicked.connect(lambda: panel.click_apply(step.id))
            self.btn_cancel = QPushButton(tr("Cancel"))
            self.btn_cancel.clicked.connect(lambda: panel.click_cancel(step.id))
            self.bar = QProgressBar()
            self.bar.setRange(0, 1000)
            self.msg = QLabel("")
            self.msg.setWordWrap(True)
            r = QHBoxLayout()
            r.addWidget(self.btn_apply)
            r.addWidget(self.btn_cancel)
            lay.addLayout(r)
            lay.addWidget(self.bar)
            lay.addWidget(self.msg)

    def _refresh_eye(self, on: bool) -> None:
        self.enable.setIcon(icons.icon("eye" if on else "eye-slash"))
        self.title.setEnabled(on)

    def set_number(self, n: int) -> None:
        self.badge.setText(str(n))

    def apply_pair_state(self, available: bool) -> None:
        if self.kind == "showthrough":
            for sl, _ in self.sliders.values():
                sl.setEnabled(available)
            self.setToolTip("" if available else tr("Pair this page with its other side to use this filter."))

    def show_param(self, name: str, spec: ps.ParamSpec, value: float) -> None:
        if name in self.sliders:
            sl, val = self.sliders[name]
            sl.blockSignals(True)
            sl.setValue(_slider_pos(spec, value))
            sl.blockSignals(False)
            val.setText(_fmt(spec, value))

    def show_neural(self, state: str, progress: float, message: str) -> None:
        running = state == "running"
        self.btn_apply.setEnabled(not running)
        self.btn_cancel.setVisible(running)
        self.bar.setVisible(running or state == "done")
        self.bar.setValue(int(progress * 1000) if running else (1000 if state == "done" else 0))
        self.msg.setText(message if state in ("error", "idle", "done") else "")


class RecipePanel(QWidget):
    recipe_changed = Signal(object)
    apply_neural = Signal(str)
    cancel_neural = Signal()
    collapse_requested = Signal()

    def __init__(self, recipe: "Recipe | None" = None, parent=None):
        super().__init__(parent)
        self._recipe = Recipe.from_json((recipe or Recipe([])).to_json())
        self._neural: "dict[str, tuple[str, float, str]]" = {}
        self._cards: "dict[str, _Card]" = {}
        self._pair_available = True

        add = QPushButton(icons.icon("plus"), " " + tr("Add filter"))
        add.setProperty("primary", True)
        menu = QMenu(add)
        for group, kinds in ps.GROUPS:
            menu.addSection(tr(group))
            for k in kinds:
                menu.addAction(tr(ps.KIND_LABELS[k]), lambda k=k: self.add_step(k))
        add.setMenu(menu)

        self._list = QVBoxLayout()
        self._list.setAlignment(Qt.AlignTop)
        host = QWidget()
        host.setLayout(self._list)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(host)

        lay = QVBoxLayout(self)
        title = QLabel(tr("Recipe"))
        title.setObjectName("panelTitle")
        top = QHBoxLayout()
        self.btn_collapse = QToolButton()
        self.btn_collapse.setIcon(icons.icon("angle-double-right"))
        self.btn_collapse.setToolTip(tr("Collapse the recipe"))
        self.btn_collapse.setAutoRaise(True)
        self.btn_collapse.clicked.connect(self.collapse_requested)
        top.addWidget(self.btn_collapse)
        top.addWidget(title, 1)
        top.addWidget(add)
        lay.addLayout(top)
        lay.addWidget(scroll, 1)
        self._rebuild()

    def set_pair_available(self, available: bool) -> None:
        self._pair_available = available
        for card in self._cards.values():
            card.apply_pair_state(available)

    def param_enabled(self, step_id: str, name: str) -> bool:
        return self._cards[step_id].sliders[name][0].isEnabled()

    # ---- model ---------------------------------------------------------------------------------
    def recipe(self) -> Recipe:
        return Recipe.from_json(self._recipe.to_json())

    def set_recipe(self, recipe: Recipe) -> None:
        """Load a recipe without emitting recipe_changed."""
        self._recipe = Recipe.from_json(recipe.to_json())
        self._neural.clear()
        self._rebuild()

    def _emit(self) -> None:
        self.recipe_changed.emit(self.recipe())

    def _find(self, step_id: str) -> int:
        return next(i for i, s in enumerate(self._recipe.steps) if s.id == step_id)

    def add_step(self, kind: str) -> str:
        step = Step(uuid.uuid4().hex[:8], kind, dict(filters.REGISTRY[kind].defaults))
        self._recipe.steps.append(step)
        self._rebuild()
        self._emit()
        return step.id

    def remove_step(self, step_id: str) -> None:
        del self._recipe.steps[self._find(step_id)]
        self._neural.pop(step_id, None)
        self._rebuild()
        self._emit()

    def move_step(self, step_id: str, delta: int) -> None:
        i = self._find(step_id)
        j = i + delta
        if not 0 <= j < len(self._recipe.steps):
            return
        steps = self._recipe.steps
        steps[i], steps[j] = steps[j], steps[i]
        self._rebuild()
        self._emit()

    def set_enabled(self, step_id: str, on: bool) -> None:
        step = self._recipe.steps[self._find(step_id)]
        if step.enabled != on:
            step.enabled = on
            if step_id in self._cards and self._cards[step_id].enable.isChecked() != on:
                self._cards[step_id].enable.setChecked(on)
            self._emit()

    def set_param(self, step_id: str, name: str, value) -> None:
        step = self._recipe.steps[self._find(step_id)]
        if name == "checkpoint":
            step.params[name] = str(value)
        else:
            spec = ps.spec_for(step.kind, name)
            value = max(spec.minimum, min(spec.maximum, float(value)))
            value = int(round(value)) if spec.integer else round(value, 4)
            step.params[name] = value
            if step_id in self._cards:
                self._cards[step_id].show_param(name, spec, value)
        self._emit()

    # ---- neural controls ---------------------------------------------------------------------------
    def click_apply(self, step_id: str) -> None:
        self.apply_neural.emit(step_id)

    def click_cancel(self, step_id: str) -> None:
        self.cancel_neural.emit()

    def set_neural_state(self, step_id: str, state: str, progress: float = 0.0, message: str = "") -> None:
        self._neural[step_id] = (state, progress, message)
        if step_id in self._cards and self._cards[step_id].kind == "docentr":
            self._cards[step_id].show_neural(state, progress, message)

    def neural_progress(self, step_id: str) -> float:
        return self._neural.get(step_id, ("idle", 0.0, ""))[1]

    def neural_message(self, step_id: str) -> str:
        return self._neural.get(step_id, ("idle", 0.0, ""))[2]

    # ---- view -----------------------------------------------------------------------------------------
    def _rebuild(self) -> None:
        while self._list.count():
            w = self._list.takeAt(0).widget()
            if w is not None:
                w.hide()                 # gone immediately; deleteLater alone waits for the event loop
                w.setParent(None)
                w.deleteLater()
        self._cards.clear()
        for n, step in enumerate(self._recipe.steps, 1):
            card = _Card(self, step)
            card.set_number(n)
            self._list.addWidget(card)
            self._cards[step.id] = card
            if step.kind == "docentr":
                st = self._neural.get(step.id, ("idle", 0.0, ""))
                card.show_neural(*st)
