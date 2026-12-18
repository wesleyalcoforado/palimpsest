from palimpsest.core.recipe import Recipe, Step


def _r():
    return Recipe([
        Step("a", "illumination", {"radius": 41}),
        Step("b", "sauvola", {"window": 51, "k": 0.2}),
        Step("c", "despeckle", {"min_area": 12}),
    ])


def test_json_roundtrip_equal():
    r = _r()
    r.steps[1].enabled = False
    assert Recipe.from_json(r.to_json()) == r


def test_prefix_key_ignores_later_steps_and_changes_with_earlier():
    r = _r()
    k = r.prefix_key("b")
    r.steps[2].params["min_area"] = 99          # later step: no change
    assert r.prefix_key("b") == k
    r.steps[0].params["radius"] = 31            # earlier step: change
    assert r.prefix_key("b") != k


def test_prefix_key_ignores_step_ids_but_not_order():
    r = _r()
    k = r.prefix_key("b")
    renamed = Recipe([Step("x", s.kind, dict(s.params)) for s in r.steps])
    renamed.steps[1].id = "y"
    assert renamed.prefix_key("y") == k
    swapped = Recipe([r.steps[1], r.steps[0], r.steps[2]])
    assert swapped.prefix_key("b") != k
