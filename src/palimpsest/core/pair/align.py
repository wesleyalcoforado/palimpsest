"""Align the mirrored verso onto the recto (port of the align.py prototype).

Cue: each side's ink also shows through (blurred) on the other, so smoothed
darkness maps of the recto and the mirrored verso correlate when aligned.
Coarse: ECC homography on a pyramid. Fine: dense DIS flow on the smoothed maps.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class AlignInfo:
    ncc_before: float
    ncc_homography: float
    ncc_final: float
    flow_p99_px: float      # 99th percentile of residual flow magnitude, central region only
    doubtful: bool


MAX_FLOW_FRAC = 0.04        # residual flow is clamped to 4 % of the long side
DOUBTFUL_FLOW_FRAC = 0.03   # p99 flow above 3 % of the long side is suspicious
DOUBTFUL_NCC = 0.7


def is_doubtful(ncc_final: float, flow_p99_px: float, shape) -> bool:
    return ncc_final < DOUBTFUL_NCC or flow_p99_px > DOUBTFUL_FLOW_FRAC * max(shape[:2])


def _gray(img):
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _darkness(gray: np.ndarray, sigma: float) -> np.ndarray:
    g = gray.astype(np.float32) / 255
    bg = cv2.GaussianBlur(g, (0, 0), max(gray.shape) / 25)
    d = np.clip(1 - g / np.maximum(bg, 1e-3), 0, 1)
    return cv2.GaussianBlur(d, (0, 0), sigma)


def _ecc_homography(ref, mov, scales=(0.125, 0.25, 0.5)) -> np.ndarray:
    H = np.eye(3, dtype=np.float32)
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6)
    for s in scales:
        r = cv2.resize(ref, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        m = cv2.resize(mov, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        S = np.diag([s, s, 1]).astype(np.float32)
        Hs = S @ H @ np.linalg.inv(S)
        try:
            _, Hs = cv2.findTransformECC(r, m, Hs.astype(np.float32),
                                         cv2.MOTION_HOMOGRAPHY, crit, None, 5)
        except cv2.error:
            break                       # keep the best homography found so far
        H = np.linalg.inv(S) @ Hs @ S
    return H.astype(np.float32)


def _warp(img, H, shape):
    return cv2.warpPerspective(img, H, (shape[1], shape[0]),
                               flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_REPLICATE)


def _refine_flow(ref_d, mov_d, scale=0.25):
    r = cv2.resize(ref_d, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    m = cv2.resize(mov_d, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    to8 = lambda x: np.clip(x / max(x.max(), 1e-6) * 255, 0, 255).astype(np.uint8)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    flow = dis.calc(to8(r), to8(m), None)
    flow = cv2.GaussianBlur(flow, (0, 0), 15)      # page deformation is low-frequency
    flow = cv2.resize(flow, (ref_d.shape[1], ref_d.shape[0])) / scale
    # Unrelated texture can drag the flow far away (seen: ~200 px on blank margins
    # while the median was 5 px). Real deformation is small: clamp it.
    mag = np.hypot(flow[..., 0], flow[..., 1])
    limit = MAX_FLOW_FRAC * max(ref_d.shape[:2])
    return flow * np.minimum(1.0, limit / np.maximum(mag, 1e-6))[..., None]


def _apply_flow(img, flow):
    h, w = flow.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx + flow[..., 0], gy + flow[..., 1], cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def _ncc(a, b) -> float:
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))


def align(recto: np.ndarray, verso: np.ndarray, sigma: float = 4.0):
    """Return (verso mirrored+warped into the recto frame, AlignInfo)."""
    h, w = recto.shape[:2]
    verso_m = cv2.resize(cv2.flip(verso, 1), (w, h), interpolation=cv2.INTER_AREA)
    dr, dv = _darkness(_gray(recto), sigma), _darkness(_gray(verso_m), sigma)
    before = _ncc(dr, dv)
    Hm = _ecc_homography(dr, dv)
    verso_h, dv_h = _warp(verso_m, Hm, (h, w)), _warp(dv, Hm, (h, w))
    after_h = _ncc(dr, dv_h)
    flow = _refine_flow(dr, dv_h)
    out, dv_out = _apply_flow(verso_h, flow), _apply_flow(dv_h, flow)
    final = _ncc(dr, dv_out)
    # Judge the flow where there is content: on the real 1793 pair 98 % of the
    # large displacements sat in the outer 10 % band (blank margins).
    m = int(0.1 * min(h, w))
    centre = flow[m:h - m, m:w - m]
    p99 = float(np.percentile(np.hypot(centre[..., 0], centre[..., 1]), 99))
    return out, AlignInfo(before, after_h, final, p99, is_doubtful(final, p99, (h, w)))


def overlay(recto: np.ndarray, verso_aligned: np.ndarray) -> np.ndarray:
    """Recto in the red channel, aligned verso in cyan: matching ink looks dark."""
    gr, gv = _gray(recto), _gray(verso_aligned)
    return np.dstack([gv, gv, gr])           # BGR: B,G from verso, R from recto
