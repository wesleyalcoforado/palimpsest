import threading
import time

import numpy as np
import pytest
from PIL import Image

from palimpsest.core import neural, session as S
from palimpsest.core.jobs import JobManager
from palimpsest.core.recipe import Recipe, Step


def _wait(jm, job_id, states=("done", "error", "cancelled"), timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        st = jm.get(job_id)
        if st.state in states:
            return st
        time.sleep(0.01)
    raise AssertionError("job did not finish")


# ---- JobManager -----------------------------------------------------------------
def test_job_error_is_reported_not_raised():
    jm = JobManager()
    jid = jm.submit(lambda progress, cancel: 1 / 0)
    st = _wait(jm, jid)
    assert st.state == "error" and "division" in st.error


def test_job_result_and_progress_updates():
    jm = JobManager()
    seen = []

    def fn(progress, cancel):
        progress(0.5)
        return 42

    jid = jm.submit(fn, on_update=lambda st: seen.append((st.state, st.progress)))
    st = _wait(jm, jid)
    assert st.state == "done" and st.result == 42
    assert ("running", 0.5) in seen


def test_cancel_running_job():
    jm = JobManager()
    started = threading.Event()

    def fn(progress, cancel):
        started.set()
        while not cancel.is_set():
            time.sleep(0.01)
        raise neural.Cancelled()

    jid = jm.submit(fn)
    assert started.wait(5)
    jm.cancel(jid)
    assert _wait(jm, jid).state == "cancelled"


def test_cancel_queued_job_never_runs():
    jm = JobManager()
    gate, ran = threading.Event(), []
    first = jm.submit(lambda p, c: gate.wait(5))
    second = jm.submit(lambda p, c: ran.append(1))
    jm.cancel(second)
    gate.set()
    _wait(jm, first)
    assert _wait(jm, second).state == "cancelled" and ran == []


# ---- Session ---------------------------------------------------------------------
def _folder(tmp_path, n=3):
    d = tmp_path / "originals"
    d.mkdir()
    for i in range(n):
        arr = np.full((120, 160, 3), 220, np.uint8)
        arr[50:54, 20:140] = 30 + i
        Image.fromarray(arr).save(d / f"p{i + 1}.png")
    return d


@pytest.fixture
def sess(tmp_path, tmp_cache):
    s = S.Session(weights_dir=tmp_path / "weights", source_base_url="http://unused")
    yield s
    s.close()


def test_replicate_copies_steps_not_pairing(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    r = Recipe([Step("s", "sauvola", {"window": 51, "k": 0.2})])
    sess.pairings[pages[0].id] = object()          # a pairing exists on page 1
    out = sess.replicate(r, [pages[1].id, pages[2].id])
    assert set(out) == {pages[1].id, pages[2].id}
    assert out[pages[1].id] == r and out[pages[1].id] is not r
    assert pages[1].id not in sess.pairings and pages[2].id not in sess.pairings
    assert sess.recipe_for(pages[1].id) == r


def test_preview_returns_image_and_pending_neural(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    res = sess.preview(pages[0].id, r, 100)
    assert res.pending_neural is True


def test_neural_raw_cached_threshold_change_does_not_rerun(sess, tmp_path, monkeypatch):
    calls = []

    def fake_run_raw(img, checkpoint, device, progress, cancel, batch=8):
        calls.append(img.shape)
        progress(1.0)
        return np.full(img.shape[:2], 0.7, np.float32)

    monkeypatch.setattr(neural, "run_raw", fake_run_raw)
    monkeypatch.setattr(S, "_checkpoint_path", lambda session, year: tmp_path / "fake.pt")
    pages = sess.open(_folder(tmp_path))
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    _wait(sess.jobs, sess.run_neural(pages[0].id, r, "n"))
    assert len(calls) == 1
    img1 = sess.preview(pages[0].id, r, 100).image
    r.steps[0].params["threshold"] = 0.9           # slider move: raw stays valid
    _wait(sess.jobs, sess.run_neural(pages[0].id, r, "n"))
    img2 = sess.preview(pages[0].id, r, 100).image
    assert len(calls) == 1
    assert img1.mean() > img2.mean()
    r.steps.insert(0, Step("i", "illumination", {"radius": 41}))   # earlier step: invalidate
    _wait(sess.jobs, sess.run_neural(pages[0].id, r, "n"))
    assert len(calls) == 2


def test_neural_missing_weights_reports_error(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    st = _wait(sess.jobs, sess.run_neural(pages[0].id, r, "n"))
    assert st.state == "error" and "weights" in st.error.lower()


def test_batch_skips_showthrough_on_unpaired_page_and_reports_it(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    ids = [p.id for p in pages]
    verso = np.full((120, 160, 3), 220, np.uint8)
    sess.pairings[ids[0]] = S.PairResult(verso_id=ids[1], verso_side=None, gutter_x=None,
                                         verso_aligned=verso, overlay=verso, info=None)  # 2, 3 unpaired
    r = Recipe([Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    st = _wait(sess.jobs, sess.run_batch(ids, r))
    assert st.state == "done"
    assert st.result.skipped_unpaired == [ids[1], ids[2]]
    assert st.result.done == ids


def test_session_never_writes_next_to_originals(sess, tmp_path):
    d = _folder(tmp_path)
    before = sorted((p.name, p.stat().st_mtime_ns) for p in d.iterdir())
    pages = sess.open(d)
    r = Recipe([Step("s", "sauvola", {"window": 51, "k": 0.2})])
    sess.thumbnail(pages[0].id)
    sess.preview(pages[0].id, r, 100)
    sess.set_crop(pages[0].id, (10, 10, 100, 80))
    sess.preview(pages[0].id, r, 100)
    assert sorted((p.name, p.stat().st_mtime_ns) for p in d.iterdir()) == before


def test_crop_changes_effective_page(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    full = sess.preview(pages[0].id, Recipe([]), 400).image
    sess.set_crop(pages[0].id, (10, 20, 100, 60))
    cropped = sess.preview(pages[0].id, Recipe([]), 400).image
    assert full.shape[:2] == (120, 160) and cropped.shape[:2] == (60, 100)
    sess.set_crop(pages[0].id, None)
    assert sess.preview(pages[0].id, Recipe([]), 400).image.shape[:2] == (120, 160)


def test_auto_crop_finds_sheet_on_dark_background(sess, tmp_path):
    d = tmp_path / "dark"
    d.mkdir()
    arr = np.full((400, 600, 3), 15, np.uint8)
    arr[80:320, 100:500] = 225
    Image.fromarray(arr).save(d / "x.png")
    page = sess.open(d)[0]
    x, y, w, h = sess.auto_crop(page.id)
    assert abs(w - 400) < 12 and abs(h - 240) < 12 and abs(x - 100) < 12


def _strokes(seed, n=30):
    import cv2
    rng = np.random.default_rng(seed)
    m = np.full((300, 400, 3), 230, np.uint8)
    for _ in range(n):
        x, y = int(rng.integers(20, 250)), int(rng.integers(20, 280))
        cv2.line(m, (x, y), (x + int(rng.integers(40, 120)), y), (30, 30, 30), 3)
    return m


def test_pair_returns_overlay_info_and_enables_showthrough_preview(sess, tmp_path):
    import cv2
    d = tmp_path / "pair"
    d.mkdir()
    rec, ver = _strokes(1), _strokes(2)
    Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB)).save(d / "a_recto.png")
    Image.fromarray(cv2.cvtColor(cv2.flip(ver, 1), cv2.COLOR_BGR2RGB)).save(d / "b_verso.png")
    pages = sess.open(d)
    res = sess.pair(pages[0].id, pages[1].id, verso_side=None)
    assert res.overlay.shape[:2] == rec.shape[:2]
    assert hasattr(res.info, "ncc_final") and sess.pairings[pages[0].id] is res
    r = Recipe([Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    out = sess.preview(pages[0].id, r, 300)
    assert out.pair_missing is False and out.image.ndim == 2
    assert sess.preview(pages[1].id, r, 300).pair_missing is True    # verso page itself unpaired


def test_pack_dir_is_forwarded_to_the_neural_worker(tmp_path, monkeypatch, tmp_cache):
    seen = {}

    def fake_run_raw(img, checkpoint, device, progress, cancel, batch=8, pack_dir=None):
        seen["pack_dir"] = pack_dir
        return np.full(img.shape[:2], 0.7, np.float32)

    monkeypatch.setattr(neural, "run_raw", fake_run_raw)
    monkeypatch.setattr(S, "_checkpoint_path", lambda session, year: tmp_path / "fake.pt")
    (tmp_path / "pack" / "torch").mkdir(parents=True)
    (tmp_path / "pack" / "torch" / "__init__.py").write_text("")
    s = S.Session(weights_dir=tmp_path / "w", pack_dir=tmp_path / "pack")
    try:
        pages = s.open(_folder(tmp_path))
        r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
        _wait(s.jobs, s.run_neural(pages[0].id, r, "n"))
    finally:
        s.close()
    assert seen["pack_dir"] == tmp_path / "pack"


def test_neural_run_without_the_pack_asks_to_download_it(tmp_path, monkeypatch, tmp_cache):
    monkeypatch.setattr(S, "_checkpoint_path", lambda session, year: tmp_path / "fake.pt")
    s = S.Session(weights_dir=tmp_path / "w", pack_dir=tmp_path / "pack")      # nothing unpacked there
    try:
        pages = s.open(_folder(tmp_path))
        r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
        job = s.run_neural(pages[0].id, r, "n")
        _wait(s.jobs, job)
        assert "weights dialog" in s.jobs.get(job).error
    finally:
        s.close()
