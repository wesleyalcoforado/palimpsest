"""Filter registry. Pixel-size params are in full-resolution pixels and are
multiplied by `scale` so a downscaled preview matches the full-size result."""
from dataclasses import dataclass
from typing import Callable

import cv2
import numpy as np
from skimage.filters import threshold_sauvola


@dataclass(frozen=True)
class FilterSpec:
    kind: str
    family: str          # "algorithmic" | "neural" | "pair"
    defaults: dict
    fn: "Callable | None" = None


def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _odd(v: float, minimum: int = 3) -> int:
    n = max(minimum, int(round(v)))
    return n if n % 2 else n + 1


def illumination(img, p, scale):
    g = _gray(img)
    k = _odd(p["radius"] * scale)
    bg = cv2.dilate(g, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), max(1.0, k * 0.3))
    out = g.astype(np.float32) / np.maximum(bg.astype(np.float32), 1) * 255
    return np.clip(out, 0, 255).astype(np.uint8)


def sauvola(img, p, scale):
    g = _gray(img)
    t = threshold_sauvola(g, window_size=_odd(p["window"] * scale), k=p["k"])
    return np.where(g > t, 255, 0).astype(np.uint8)


def otsu(img, p, scale):
    _, out = cv2.threshold(_gray(img), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


def adaptive(img, p, scale):
    return cv2.adaptiveThreshold(_gray(img), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                 cv2.THRESH_BINARY, _odd(p["block"] * scale), p["c"])


def despeckle(img, p, scale):
    g = _gray(img)
    n, labels, stats, _ = cv2.connectedComponentsWithStats((g == 0).astype(np.uint8), 8)
    limit = max(1.0, p["min_area"] * scale * scale)
    small = np.isin(labels, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < limit])
    out = g.copy()
    out[small] = 255
    return out


REGISTRY = {s.kind: s for s in [
    FilterSpec("illumination", "algorithmic", {"radius": 41}, illumination),
    FilterSpec("sauvola", "algorithmic", {"window": 51, "k": 0.2}, sauvola),
    FilterSpec("otsu", "algorithmic", {}, otsu),
    FilterSpec("adaptive", "algorithmic", {"block": 51, "c": 10}, adaptive),
    FilterSpec("despeckle", "algorithmic", {"min_area": 12}, despeckle),
    FilterSpec("docentr", "neural", {"checkpoint": "2018", "threshold": 0.5}),
    FilterSpec("showthrough", "pair", {"k": 0.25, "sigma": 3}),
]}
