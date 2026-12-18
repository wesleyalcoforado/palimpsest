"""Two-sided show-through separation (Tonazzini-style linear mixing).

    D_r = I_r + k * B(I_v)        D_v = I_v + k * B(I_r)       (B = Gaussian blur)

Solved jointly by fixed-point iteration. `k` and `sigma` are always chosen by
the user: an automatic decorrelation fit over-subtracts (it prefers ever larger
k and destroyed real ink on the hard test page).
"""
import cv2
import numpy as np


def _odd(v: float) -> int:
    n = max(3, int(round(v)))
    return n if n % 2 else n + 1


def _paper_bg(gray, scale=1.0, k=41, blur=25):
    g = gray.astype(np.float32) / 255
    bg = cv2.dilate(g, np.ones((_odd(k * scale),) * 2, np.uint8))   # paper = brightest nearby
    return np.maximum(cv2.GaussianBlur(bg, (0, 0), max(0.5, blur * scale)), 1e-3)


def _dark_map(gray, scale=1.0):
    bg = _paper_bg(gray, scale)
    return np.clip(1 - gray.astype(np.float32) / 255 / bg, 0, 1), bg


def _solve(Dr, Dv, k, s, iters=10):
    B = lambda x: cv2.GaussianBlur(x, (0, 0), s)
    Ir, Iv = Dr.copy(), Dv.copy()
    for _ in range(iters):
        Ir, Iv = np.clip(Dr - k * B(Iv), 0, 1), np.clip(Dv - k * B(Ir), 0, 1)
    return Ir, Iv


def remove(recto: np.ndarray, verso_aligned: np.ndarray, k: float = 0.25,
           sigma: float = 3, scale: float = 1.0) -> np.ndarray:
    """Return the recto as a grayscale uint8 image with show-through removed.

    `sigma` and the paper-estimate kernels are expressed for a ~1800 px long side;
    pass scale = long_side / 1800 for other sizes."""
    gr = recto if recto.ndim == 2 else cv2.cvtColor(recto, cv2.COLOR_BGR2GRAY)
    gv = verso_aligned if verso_aligned.ndim == 2 else cv2.cvtColor(verso_aligned, cv2.COLOR_BGR2GRAY)
    Dr, bg = _dark_map(gr, scale)
    Dv, _ = _dark_map(gv, scale)
    Ir, _ = _solve(Dr, Dv, k, max(0.5, sigma * scale))
    return (np.clip(bg * (1 - Ir), 0, 1) * 255).astype(np.uint8)
