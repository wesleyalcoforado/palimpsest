import cv2
import numpy as np

from palimpsest.core import recipe as R
from palimpsest.core.recipe import Recipe, Step


def _page(sample_page):
    return cv2.imread(str(sample_page))


def _sauvola(img, scale=1.0, **kw):
    params = {"window": 51, "k": 0.2, **kw}
    return R.apply(Recipe([Step("s", "sauvola", params)]), img, scale=scale)


def test_sauvola_separates_text_from_gradient_paper(sample_page):
    out = _sauvola(_page(sample_page))
    assert set(np.unique(out)) <= {0, 255}
    stroke = out[62:64, 120:680]            # inside a 6px stroke
    paper = out[10:50, 100:700]
    assert (stroke == 0).mean() >= 0.95
    assert (paper == 255).mean() >= 0.99


def test_disabled_step_skipped(sample_page):
    img = _page(sample_page)
    r = Recipe([Step("s", "sauvola", {"window": 51, "k": 0.2}, enabled=False)])
    assert np.array_equal(R.apply(r, img), img)


def test_upto_stops_after_named_step(sample_page):
    img = _page(sample_page)
    r = Recipe([Step("a", "otsu", {}), Step("b", "despeckle", {"min_area": 10**6})])
    after_a = R.apply(r, img, upto="a")
    assert set(np.unique(after_a)) <= {0, 255} and (after_a == 0).any()


def test_params_scale_with_preview_scale(sample_page):
    img = _page(sample_page)
    full = _sauvola(img)
    half_img = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    half = _sauvola(half_img, scale=0.5)
    up = cv2.resize(half, (full.shape[1], full.shape[0]), interpolation=cv2.INTER_NEAREST)
    assert np.abs(up.astype(int) - full.astype(int)).mean() < 8


def test_despeckle_removes_small_blobs_keeps_large():
    img = np.full((100, 100), 255, np.uint8)
    img[10, 10] = 0                          # 1px speck
    img[40:60, 40:60] = 0                    # large blob
    out = R.apply(Recipe([Step("d", "despeckle", {"min_area": 12})]), img)
    assert out[10, 10] == 255 and out[50, 50] == 0


def test_illumination_flattens_gradient(sample_page):
    img = _page(sample_page)
    out = R.apply(Recipe([Step("i", "illumination", {"radius": 41})]), img)
    paper_l, paper_r = out[10:50, 20:60].mean(), out[10:50, 740:780].mean()
    assert abs(paper_l - paper_r) < 8


def test_neural_and_pair_steps_are_skipped_by_apply(sample_page):
    img = _page(sample_page)
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018"}),
                Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    assert np.array_equal(R.apply(r, img), img)
