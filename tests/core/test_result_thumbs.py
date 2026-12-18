import numpy as np
from PIL import Image

from palimpsest.core import session as S


def _sess(tmp_path, tmp_cache):
    d = tmp_path / "o"
    d.mkdir()
    Image.fromarray(np.zeros((6, 8, 3), np.uint8)).save(d / "a.png")
    s = S.Session(weights_dir=tmp_path / "w")
    pages = s.open(d)
    return s, pages[0].id


def test_result_thumbs_are_dropped_on_rotate_flip_and_reopen(tmp_path, tmp_cache):
    s, pid = _sess(tmp_path, tmp_cache)
    keep = np.zeros((4, 4), np.uint8)
    s.result_thumbs[pid] = keep
    s.rotate(pid, 1)
    assert pid not in s.result_thumbs
    s.result_thumbs[pid] = keep
    s.flip(pid, "h")
    assert pid not in s.result_thumbs
    s.result_thumbs[pid] = keep
    s.open(tmp_path / "o")
    assert s.result_thumbs == {}
    s.close()
