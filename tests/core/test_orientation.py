import cv2
import numpy as np
import pytest
from PIL import Image

from palimpsest.core import session as S, sources
from palimpsest.core.recipe import Recipe


def _asym(tmp_path, name="orig"):
    d = tmp_path / name
    d.mkdir()
    a = np.arange(6 * 8 * 3, dtype=np.uint8).reshape(6, 8, 3)       # 6 rows, 8 cols, asymmetric
    Image.fromarray(a).save(d / "a.png")
    Image.fromarray(a[::-1].copy()).save(d / "b.png")
    return d, a


@pytest.fixture
def sess(tmp_path, tmp_cache):
    s = S.Session(weights_dir=tmp_path / "w")
    yield s
    s.close()


def _img(sess, pid):
    return sources.load_page(sess.effective(pid))


def test_rotate_clockwise_matches_numpy_and_swaps_dimensions(sess, tmp_path):
    d, a = _asym(tmp_path)
    pid = sess.open(d)[0].id
    sess.rotate(pid, +1)
    assert np.array_equal(_img(sess, pid), np.rot90(a[..., ::-1], -1))  # file is RGB, the loader gives BGR
    assert _img(sess, pid).shape[:2] == (8, 6)


def test_rotate_counterclockwise_and_four_turns_is_identity(sess, tmp_path):
    d, a = _asym(tmp_path)
    pid = sess.open(d)[0].id
    base = _img(sess, pid)
    sess.rotate(pid, -1)
    assert np.array_equal(_img(sess, pid), np.rot90(base, 1))
    sess.rotate(pid, +1)
    assert np.array_equal(_img(sess, pid), base)
    for _ in range(4):
        sess.rotate(pid, +1)
    assert np.array_equal(_img(sess, pid), base)


def test_flip_horizontal_and_vertical(sess, tmp_path):
    d, _ = _asym(tmp_path)
    pid = sess.open(d)[0].id
    base = _img(sess, pid)
    sess.flip(pid, "h")
    assert np.array_equal(_img(sess, pid), base[:, ::-1])
    sess.flip(pid, "h")
    assert np.array_equal(_img(sess, pid), base)
    sess.flip(pid, "v")
    assert np.array_equal(_img(sess, pid), base[::-1])


@pytest.mark.parametrize("ops", [
    [("r", 1), ("f", "h")], [("f", "h"), ("r", 1)], [("r", -1), ("f", "v")], [("f", "v"), ("r", 1), ("f", "h")],
    [("r", 1), ("r", 1), ("f", "v"), ("r", -1)],
])
def test_any_sequence_equals_applying_the_same_operations_to_pixels(sess, tmp_path, ops):
    d, _ = _asym(tmp_path)
    pid = sess.open(d)[0].id
    want = _img(sess, pid)
    for kind, arg in ops:
        if kind == "r":
            sess.rotate(pid, arg)
            want = np.rot90(want, -arg)
        else:
            sess.flip(pid, arg)
            want = want[:, ::-1] if arg == "h" else want[::-1]
    assert np.array_equal(_img(sess, pid), want)


def test_orientation_changes_the_page_id_and_back_again(sess, tmp_path):
    d, _ = _asym(tmp_path)
    page = sess.open(d)[0]
    sess.rotate(page.id, +1)
    assert sess.effective(page.id).id != page.id
    sess.rotate(page.id, -1)
    assert sess.effective(page.id).id == page.id


def test_orientation_and_crop_compose_with_distinct_ids(sess, tmp_path):
    d, _ = _asym(tmp_path)
    page = sess.open(d)[0]
    ids = {sess.effective(page.id).id}
    sess.rotate(page.id, +1); ids.add(sess.effective(page.id).id)
    sess.set_crop(page.id, (0, 0, 4, 4)); ids.add(sess.effective(page.id).id)
    assert len(ids) == 3
    assert sources.load_page(sess.effective(page.id)).shape[:2] == (4, 4)


def test_changing_orientation_drops_crop_and_pairings_involving_the_page(sess, tmp_path):
    d, _ = _asym(tmp_path)
    p0, p1 = sess.open(d)
    v = np.zeros((4, 4, 3), np.uint8)
    sess.set_crop(p0.id, (0, 0, 4, 4))
    sess.pairings[p0.id] = S.PairResult(p1.id, None, None, v, v, None)
    sess.rotate(p0.id, +1)
    assert p0.id not in sess.crops and p0.id not in sess.pairings
    sess.pairings[p0.id] = S.PairResult(p1.id, None, None, v, v, None)
    sess.flip(p1.id, "h")                      # the verso changed frame: the recto's pairing is stale
    assert p0.id not in sess.pairings


def test_replicate_never_copies_orientation(sess, tmp_path):
    d, _ = _asym(tmp_path)
    p0, p1 = sess.open(d)
    sess.rotate(p0.id, +1)
    sess.replicate(Recipe([]), [p1.id])
    assert sess.orientation(p1.id) == (0, False)


def test_auto_crop_and_thumbnail_use_the_oriented_page(sess, tmp_path):
    d, _ = _asym(tmp_path)
    pid = sess.open(d)[0].id
    sess.rotate(pid, +1)
    t = cv2.imread(str(sess.thumbnail(pid)))
    assert t.shape[0] > t.shape[1]             # portrait now
