"""Live preview: render a recipe at screen resolution, in memory."""
from collections import OrderedDict
from dataclasses import dataclass

import cv2
import numpy as np

from . import pipeline, sources
from .recipe import Recipe
from .sources import Page

_BASE_CACHE: "OrderedDict[tuple, tuple]" = OrderedDict()
_RESULT_CACHE: "OrderedDict[tuple, tuple]" = OrderedDict()
_BASE_MAX, _RESULT_MAX = 8, 64


@dataclass
class PreviewResult:
    image: np.ndarray
    pending_neural: bool
    pair_missing: bool = False
    scale: float = 1.0          # preview pixels per source pixel


def clear_cache() -> None:
    _BASE_CACHE.clear()
    _RESULT_CACHE.clear()


def _lru_get(cache, key):
    if key in cache:
        cache.move_to_end(key)
        return cache[key]
    return None


def _lru_put(cache, key, value, limit):
    cache[key] = value
    while len(cache) > limit:
        cache.popitem(last=False)


def _base(page: Page, max_side: int):
    key = (page.id, max_side)
    hit = _lru_get(_BASE_CACHE, key)
    if hit is not None:
        return hit
    img = sources.load_page(page)
    h, w = img.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0:
        img = cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    _lru_put(_BASE_CACHE, key, (img, scale), _BASE_MAX)
    return img, scale


def render(page: Page, recipe: Recipe, max_side: int,
           neural_raw: "np.ndarray | None" = None,
           verso_aligned: "np.ndarray | None" = None) -> PreviewResult:
    key = (page.id, recipe.to_json(), max_side,
           id(neural_raw) if neural_raw is not None else None,
           id(verso_aligned) if verso_aligned is not None else None)
    hit = _lru_get(_RESULT_CACHE, key)
    if hit is not None:
        return hit[0]
    img, scale = _base(page, max_side)
    r = pipeline.run(img, recipe, scale, neural_raw=neural_raw, verso_aligned=verso_aligned)
    result = PreviewResult(r.image, r.pending_neural, r.pair_missing, scale)
    # keep the arrays alive so their id() cannot be reused while the entry exists
    _lru_put(_RESULT_CACHE, key, (result, neural_raw, verso_aligned), _RESULT_MAX)
    return result
