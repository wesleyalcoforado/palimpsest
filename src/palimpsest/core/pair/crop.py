"""Crop sheets out of dark-background photos (port of the prep.py prototype)."""
import cv2
import numpy as np


def _paper_bbox(gray: np.ndarray, x0: int = 0, x1: "int | None" = None):
    x1 = x1 or gray.shape[1]
    sub = cv2.GaussianBlur(gray[:, x0:x1], (0, 0), 5)
    _, m = cv2.threshold(sub, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return x0, 0, x1 - x0, gray.shape[0]
    i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, _ = st[i]
    return int(x + x0), int(y), int(w), int(h)


def _gray(img):
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def sheet_box(img: np.ndarray):
    """(x, y, w, h) of the paper sheet on a dark background."""
    return _paper_bbox(_gray(img))


def sheet(img: np.ndarray) -> np.ndarray:
    x, y, w, h = sheet_box(img)
    return img[y:y + h, x:x + w]


def spread_half(img: np.ndarray, side: str, gutter_x: "int | None" = None):
    """One page of a two-page spread. Returns (crop, gutter_x used)."""
    if side not in ("left", "right"):
        raise ValueError("side must be 'left' or 'right'")
    g = _gray(img)
    W = g.shape[1]
    if gutter_x is None:
        cols = cv2.GaussianBlur(g.mean(axis=0).astype(np.float32).reshape(1, -1), (0, 0), 8).ravel()
        lo, hi = int(0.42 * W), int(0.58 * W)
        gutter_x = lo + int(np.argmin(cols[lo:hi]))
    x0, x1 = (0, gutter_x) if side == "left" else (gutter_x, W)
    x, y, w, h = _paper_bbox(g, x0, x1)
    return img[y:y + h, x:x + w], int(gutter_x)
