import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def tmp_cache(tmp_path, monkeypatch):
    from palimpsest.core import paths

    cache = tmp_path / "cache"
    monkeypatch.setattr(paths, "cache_dir", lambda: _ensure(cache))
    return cache


def _ensure(p):
    p.mkdir(parents=True, exist_ok=True)
    return p


@pytest.fixture
def sample_page(tmp_path):
    """800x600 synthetic page: gradient paper with dark text-like strokes."""
    h, w = 600, 800
    yy, xx = np.mgrid[0:h, 0:w]
    paper = 200 + 40 * (xx / w) - 25 * (yy / h)
    img = np.clip(paper, 0, 255).astype(np.uint8)
    for row in range(60, 540, 40):
        img[row:row + 6, 80:720] = 40
    rgb = np.stack([img, img, img], axis=-1)
    p = tmp_path / "page.png"
    Image.fromarray(rgb).save(p)
    return p
