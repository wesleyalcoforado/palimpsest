import numpy as np

from palimpsest.core import pipeline
from palimpsest.core.recipe import Recipe, Step


def _img():
    img = np.full((100, 100, 3), 220, np.uint8)
    img[40:44, 10:90] = 30
    return img


def test_neural_without_raw_is_pending_and_skipped():
    r = Recipe([Step("n", "docentr", {"threshold": 0.5})])
    res = pipeline.run(_img(), r, 1.0)
    assert res.pending_neural and np.array_equal(res.image, _img())


def test_pair_step_without_verso_is_reported_missing():
    r = Recipe([Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    assert pipeline.run(_img(), r, 1.0).pair_missing is True


def test_pair_step_with_verso_runs_removal():
    r = Recipe([Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    res = pipeline.run(_img(), r, 1.0, verso_aligned=_img())
    assert res.pair_missing is False and res.image.ndim == 2


def test_stop_before_excludes_the_named_step():
    r = Recipe([Step("a", "otsu", {}), Step("n", "docentr", {"threshold": 0.5}),
                Step("c", "despeckle", {"min_area": 12})])
    res = pipeline.run(_img(), r, 1.0, stop_before="n")
    assert set(np.unique(res.image)) <= {0, 255}      # otsu ran, nothing after it
