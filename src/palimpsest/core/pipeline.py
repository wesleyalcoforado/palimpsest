"""Run a recipe over an image. The one place that interprets every filter family."""
from dataclasses import dataclass

import cv2
import numpy as np

from . import filters
from .pair import separate
from .recipe import Recipe

WORKING_LONG_SIDE = 1800   # show-through sigma/kernels are defined for this size


@dataclass
class RunResult:
    image: np.ndarray
    pending_neural: bool = False
    pair_missing: bool = False


def run(img: np.ndarray, recipe: Recipe, scale: float = 1.0, *,
        neural_raw: "np.ndarray | None" = None,
        verso_aligned: "np.ndarray | None" = None,
        stop_before: "str | None" = None) -> RunResult:
    """Apply enabled steps in order.

    scale        preview scale for pixel-size params of algorithmic filters
    neural_raw   cached DocEnTr output (0..1); without it a neural step is skipped
                 and reported as pending
    verso_aligned  aligned verso (any size; resized); without it a show-through
                 step is skipped and reported as missing
    stop_before  id of the step at which to stop (exclusive)
    """
    res = RunResult(img)
    for step in recipe.steps:
        if stop_before is not None and step.id == stop_before:
            break
        if not step.enabled:
            continue
        spec = filters.REGISTRY.get(step.kind)
        if spec is None:
            continue
        params = {**spec.defaults, **step.params}
        cur = res.image
        if spec.family == "algorithmic":
            res.image = spec.fn(cur, params, scale)
        elif spec.family == "neural":
            if neural_raw is None:
                res.pending_neural = True
            else:
                raw = cv2.resize(neural_raw, (cur.shape[1], cur.shape[0]),
                                 interpolation=cv2.INTER_LINEAR)
                res.image = np.where(raw > params["threshold"], 255, 0).astype(np.uint8)
        elif spec.family == "pair":
            if verso_aligned is None:
                res.pair_missing = True
            else:
                verso = cv2.resize(verso_aligned, (cur.shape[1], cur.shape[0]),
                                   interpolation=cv2.INTER_AREA)
                res.image = separate.remove(cur, verso, params["k"], params["sigma"],
                                            scale=max(cur.shape[:2]) / WORKING_LONG_SIDE)
    return res
