import pytest

from palimpsest.core import filters
from palimpsest.core.recipe import Recipe
from palimpsest.ui import param_specs
from palimpsest.ui.recipe_panel import RecipePanel


@pytest.fixture
def panel(qtbot):
    p = RecipePanel(Recipe([]))
    qtbot.addWidget(p)
    p.show()
    return p


def test_every_filter_param_has_a_ui_spec():
    for kind, spec in filters.REGISTRY.items():
        names = {s.name for s in param_specs.SPECS.get(kind, [])}
        missing = set(spec.defaults) - names - ({"checkpoint"} if kind == "docentr" else set())
        assert not missing, f"{kind}: no UI spec for {missing}"


def test_add_step_uses_defaults_and_emits_once(qtbot, panel):
    with qtbot.waitSignal(panel.recipe_changed, timeout=1000) as sig:
        sid = panel.add_step("sauvola")
    r = sig.args[0]
    assert [s.kind for s in r.steps] == ["sauvola"] and r.steps[0].id == sid
    assert r.steps[0].params == {"window": 51, "k": 0.2}


def test_reorder_remove_and_disable(qtbot, panel):
    a, b = panel.add_step("illumination"), panel.add_step("sauvola")
    panel.move_step(b, -1)
    assert [s.id for s in panel.recipe().steps] == [b, a]
    panel.set_enabled(a, False)
    assert panel.recipe().steps[1].enabled is False
    panel.remove_step(b)
    assert [s.id for s in panel.recipe().steps] == [a]


def test_move_beyond_edges_is_a_noop(qtbot, panel):
    a = panel.add_step("otsu")
    with qtbot.assertNotEmitted(panel.recipe_changed):
        panel.move_step(a, -1)
        panel.move_step(a, +1)


def test_set_param_emits_and_clamps_to_spec(qtbot, panel):
    sid = panel.add_step("sauvola")
    with qtbot.waitSignal(panel.recipe_changed, timeout=1000) as sig:
        panel.set_param(sid, "k", 0.35)
    assert sig.args[0].steps[0].params["k"] == pytest.approx(0.35)
    panel.set_param(sid, "k", 99)
    assert panel.recipe().steps[0].params["k"] == pytest.approx(param_specs.spec_for("sauvola", "k").maximum)


def test_neural_step_exposes_apply_and_cancel(qtbot, panel):
    sid = panel.add_step("docentr")
    with qtbot.waitSignal(panel.apply_neural, timeout=1000) as sig:
        panel.click_apply(sid)
    assert sig.args == [sid]
    panel.set_neural_state(sid, "running", 0.4)
    with qtbot.waitSignal(panel.cancel_neural, timeout=1000):
        panel.click_cancel(sid)


def test_loading_a_recipe_rebuilds_the_cards(qtbot, panel):
    panel.add_step("otsu")
    r = Recipe.from_json('[{"id": "x1", "kind": "sauvola", "params": {"window": 31, "k": 0.1}, "enabled": true}]')
    panel.set_recipe(r)
    assert [s.id for s in panel.recipe().steps] == ["x1"]
    assert panel.recipe().steps[0].params["window"] == 31
