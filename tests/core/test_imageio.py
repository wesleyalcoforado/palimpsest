import numpy as np
import pytest
from PIL import Image

from palimpsest.core import imageio


def test_exif_rotation_applied(tmp_path):
    img = Image.new("RGB", (40, 20), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 CW when displayed
    p = tmp_path / "r.jpg"
    img.save(p, exif=exif)
    out = imageio.load_bgr(p)
    assert out.shape[:2] == (40, 20)


@pytest.mark.parametrize("mode", ["L", "RGBA", "I;16", "CMYK", "P"])
def test_modes_load(tmp_path, mode):
    if mode == "I;16":
        arr = (np.random.rand(30, 50) * 65535).astype(np.uint16)
        img = Image.fromarray(arr)
        p = tmp_path / "m.png"
        img.save(p)
    else:
        img = Image.new(mode, (50, 30))
        p = tmp_path / ("m.tif" if mode == "CMYK" else "m.png")
        img.save(p)
    out = imageio.load_bgr(p)
    assert out.shape == (30, 50, 3) and out.dtype == np.uint8


def test_too_large_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(imageio, "MAX_PIXELS", 100)
    p = tmp_path / "big.png"
    Image.new("RGB", (20, 20)).save(p)
    with pytest.raises(imageio.ImageTooLarge):
        imageio.load_bgr(p)
