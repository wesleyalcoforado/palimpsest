import time

import numpy as np
import pytest

from palimpsest.core import filters, preview, sources
from palimpsest.core.recipe import Recipe, Step


def _page(sample_page):
    return sources.open_set(sample_page.parent)[0]


def _sauvola_recipe(**kw):
    return Recipe([Step("s", "sauvola", {"window": 51, "k": 0.2, **kw})])


def test_preview_is_downscaled_to_max_side(sample_page, tmp_cache):
    res = preview.render(_page(sample_page), _sauvola_recipe(), max_side=400)
    assert max(res.image.shape[:2]) == 400
    assert res.pending_neural is False


def test_second_call_hits_cache(sample_page, tmp_cache, monkeypatch):
    calls = []
    real = filters.REGISTRY["sauvola"]

    def counting(img, p, scale):
        calls.append(1)
        return real.fn(img, p, scale)

    monkeypatch.setitem(filters.REGISTRY, "sauvola",
                        filters.FilterSpec("sauvola", "algorithmic", real.defaults, counting))
    page, r = _page(sample_page), _sauvola_recipe()
    preview.clear_cache()
    preview.render(page, r, 400)
    preview.render(page, r, 400)
    assert len(calls) == 1
    preview.render(page, _sauvola_recipe(k=0.3), 400)
    assert len(calls) == 2


def test_neural_step_without_raw_flags_pending(sample_page, tmp_cache):
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018"})])
    res = preview.render(_page(sample_page), r, 400)
    assert res.pending_neural is True


def test_neural_step_uses_raw_when_given(sample_page, tmp_cache):
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    raw = np.zeros((600, 800), np.float32)
    raw[:, :400] = 1.0                       # left half white, right half black
    res = preview.render(_page(sample_page), r, 400, neural_raw=raw)
    assert res.pending_neural is False
    assert res.image[100, 50] == 255 and res.image[100, 350] == 0


def test_threshold_change_reuses_raw_without_rerun(sample_page, tmp_cache):
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.3})])
    raw = np.full((600, 800), 0.4, np.float32)
    low = preview.render(_page(sample_page), r, 400, neural_raw=raw).image
    r.steps[0].params["threshold"] = 0.6
    high = preview.render(_page(sample_page), r, 400, neural_raw=raw).image
    assert low.mean() > high.mean()


@pytest.mark.perf
def test_1600px_sauvola_under_budget(tmp_path, tmp_cache):
    from PIL import Image
    rng = np.random.default_rng(0)
    Image.fromarray((rng.random((2400, 3200)) * 255).astype(np.uint8)).save(tmp_path / "big.png")
    page = sources.open_set(tmp_path)[0]
    r = _sauvola_recipe()
    preview.render(page, r, 1600)            # warm-up (loads + caches the base)
    t = time.perf_counter()
    preview.render(page, _sauvola_recipe(k=0.25), 1600)
    assert (time.perf_counter() - t) * 1000 < 150


def test_preview_reports_scale_relative_to_source(sample_page, tmp_cache):
    res = preview.render(_page(sample_page), Recipe([]), max_side=400)
    assert abs(res.scale - 400 / 800) < 1e-6
    big = preview.render(_page(sample_page), Recipe([]), max_side=5000)
    assert big.scale == 1.0                     # never upscaled
