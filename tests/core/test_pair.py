import cv2
import numpy as np
import pytest

from palimpsest.core.pair import align as A
from palimpsest.core.pair import crop, separate

H, W = 600, 800


def _ink(seed, n=40):
    """Text-like strokes: darkness map in [0,1] (1 = black ink)."""
    rng = np.random.default_rng(seed)
    m = np.zeros((H, W), np.float32)
    for _ in range(n):
        x, y = int(rng.integers(40, W - 200)), int(rng.integers(40, H - 40))
        if rng.random() < 0.7:
            cv2.line(m, (x, y), (x + int(rng.integers(60, 180)), y), 1.0, 3)
        else:
            cv2.line(m, (x, y), (x, y + int(rng.integers(20, 60))), 1.0, 3)
    return m


def _gray_from_darkness(d):
    return np.repeat((230 * (1 - np.clip(d, 0, 1)))[..., None], 3, axis=2).astype(np.uint8)


def _blur(x, s=3):
    return cv2.GaussianBlur(x, (0, 0), s)


def _pair(k=0.25):
    ink_r, ink_v = _ink(1), _ink(2)
    obs_r = ink_r + k * _blur(ink_v)
    obs_v = ink_v + k * _blur(ink_r)       # verso as seen in the recto frame
    return ink_r, ink_v, obs_r, obs_v


def _warp_verso(obs_v):
    M = cv2.getRotationMatrix2D((W / 2, H / 2), 1.5, 1.0)
    M[:, 2] += (12, -8)
    warped = cv2.warpAffine(obs_v, M, (W, H), borderValue=0)
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    return cv2.remap(warped, gx + 3 * np.sin(gy / 90), gy + 3 * np.cos(gx / 120), cv2.INTER_LINEAR)


def _dark(img):
    return 1 - img[..., 0].astype(np.float32) / 230


def test_align_recovers_warp():
    _, _, obs_r, obs_v = _pair(k=0.6)
    verso_photo = cv2.flip(_gray_from_darkness(_warp_verso(obs_v)), 1)   # verso photos are mirrored
    aligned, info = A.align(_gray_from_darkness(obs_r), verso_photo)
    truth = _blur(obs_v)
    err_before = np.abs(_blur(_warp_verso(obs_v)) - truth).mean()
    err_after = np.abs(_blur(_dark(aligned)) - truth).mean()
    assert err_after < 0.5 * err_before            # real correction, not just a higher NCC
    assert info.ncc_final > info.ncc_before


def test_perfect_alignment_is_not_distorted_by_flow():
    _, _, obs_r, obs_v = _pair(k=0.6)
    verso_photo = cv2.flip(_gray_from_darkness(obs_v), 1)
    aligned, info = A.align(_gray_from_darkness(obs_r), verso_photo)
    assert info.flow_p99_px < 0.03 * max(H, W)
    assert np.abs(_blur(_dark(aligned)) - _blur(obs_v)).mean() < 0.02


def test_is_doubtful_rule():
    assert A.is_doubtful(0.69, 1.0, (600, 800)) is True        # low correlation
    assert A.is_doubtful(0.9, 0.031 * 800, (600, 800)) is True  # large flow
    assert A.is_doubtful(0.9, 0.02 * 800, (600, 800)) is False


def test_unrelated_images_flagged_doubtful():
    r = _gray_from_darkness(_ink(5))
    v = _gray_from_darkness(_ink(6))
    _, info = A.align(r, cv2.flip(v, 1))
    assert info.doubtful is True


def test_remove_reduces_ghost_keeps_ink():
    ink_r, ink_v, obs_r, obs_v = _pair(k=0.25)
    cleaned = separate.remove(_gray_from_darkness(obs_r), _gray_from_darkness(obs_v))
    d_clean = 1 - cleaned.astype(np.float32) / cleaned.max()
    d_obs = obs_r
    ghost_zone = (cv2.dilate(ink_r, np.ones((9, 9), np.uint8)) == 0) & (_blur(ink_v) > 0.15)
    assert ghost_zone.sum() > 500
    assert d_clean[ghost_zone].mean() < 0.5 * d_obs[ghost_zone].mean()
    ink_zone = ink_r > 0.9
    assert d_clean[ink_zone].mean() > 0.9 * ink_r[ink_zone].mean() * 0.9


def test_remove_default_k_is_025():
    import inspect
    sig = inspect.signature(separate.remove)
    assert sig.parameters["k"].default == 0.25 and sig.parameters["sigma"].default == 3


def test_no_autofit_symbol():
    assert not any("fit" in name for name in dir(separate))


def _spread():
    img = np.full((400, 600, 3), 20, np.uint8)
    img[40:360, 20:290] = 220      # left page
    img[40:360, 310:580] = 200     # right page
    cv2.line(img, (60, 100), (250, 100), (30, 30, 30), 4)
    cv2.line(img, (350, 100), (540, 100), (30, 30, 30), 4)
    return img


def test_sheet_crop_dark_background():
    img = np.full((400, 600, 3), 15, np.uint8)
    img[80:320, 100:500] = 225
    out = crop.sheet(img)
    assert abs(out.shape[1] - 400) < 12 and abs(out.shape[0] - 240) < 12


def test_spread_half_left_right_and_manual_gutter():
    img = _spread()
    left, g = crop.spread_half(img, "left")
    assert abs(g - 300) < 15 and abs(left.shape[1] - 270) < 12
    assert left.mean() > 150
    right, _ = crop.spread_half(img, "right")
    assert abs(right.shape[1] - 270) < 12 and 150 < right.mean() < 215
    _, g2 = crop.spread_half(img, "left", gutter_x=305)
    assert g2 == 305


def test_remove_scales_with_working_resolution():
    ink_r, ink_v, obs_r, obs_v = _pair(k=0.25)
    r, v = _gray_from_darkness(obs_r), _gray_from_darkness(obs_v)
    full = separate.remove(r, v)
    half = separate.remove(cv2.resize(r, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA),
                           cv2.resize(v, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), scale=0.5)
    up = cv2.resize(half, (W, H), interpolation=cv2.INTER_LINEAR)
    assert np.abs(up.astype(int) - full.astype(int)).mean() < 6


def test_sheet_box_matches_sheet_crop():
    img = np.full((400, 600, 3), 15, np.uint8)
    img[80:320, 100:500] = 225
    x, y, w, h = crop.sheet_box(img)
    assert crop.sheet(img).shape[:2] == (h, w) and abs(x - 100) < 12 and abs(y - 80) < 12
