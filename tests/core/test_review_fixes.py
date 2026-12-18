"""Regression tests for the whole-branch review (C1, I1, I3, I5, I6, I7)."""
import threading
import time
import unicodedata

import numpy as np
import pytest
from PIL import Image

from palimpsest.core import jobs as J, neural, project, session as S, sources
from palimpsest.core.recipe import Recipe, Step


def _folder(tmp_path, n=3, name="originals"):
    d = tmp_path / name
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


def _wait(jm, jid, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        st = jm.get(jid)
        if st.state in ("done", "error", "cancelled"):
            return st
        time.sleep(0.01)
    raise AssertionError("job did not finish")


# ---- C1 ---------------------------------------------------------------------------
def test_neural_cache_key_changes_with_the_pairing_when_showthrough_precedes(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    pid = pages[0].id
    r = Recipe([Step("s", "showthrough", {"k": 0.25, "sigma": 3}),
                Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    k_unpaired = sess._raw_key(pid, r, r.steps[1])
    v1 = np.full((120, 160, 3), 200, np.uint8)
    sess.pairings[pid] = S.PairResult(pages[1].id, None, None, v1, v1, None)
    k_paired = sess._raw_key(pid, r, r.steps[1])
    v2 = np.full((120, 160, 3), 100, np.uint8)
    sess.pairings[pid] = S.PairResult(pages[1].id, None, None, v2, v2, None)
    k_other = sess._raw_key(pid, r, r.steps[1])
    assert len({k_unpaired, k_paired, k_other}) == 3


def test_neural_cache_key_ignores_pairing_without_a_showthrough_step(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    pid = pages[0].id
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    before = sess._raw_key(pid, r, r.steps[0])
    v = np.full((120, 160, 3), 200, np.uint8)
    sess.pairings[pid] = S.PairResult(pages[1].id, None, None, v, v, None)
    assert sess._raw_key(pid, r, r.steps[0]) == before


def test_page_id_changes_when_the_file_content_changes(tmp_path):
    d = _folder(tmp_path, 1)
    before = sources.open_set(d)[0].id
    time.sleep(0.01)
    Image.fromarray(np.zeros((50, 70, 3), np.uint8)).save(d / "p1.png")
    assert sources.open_set(d)[0].id != before


# ---- I1 ---------------------------------------------------------------------------
def test_pdf_rendering_is_serialised_across_threads(tmp_path, monkeypatch):
    live, peak, lock = [0], [0], threading.Lock()

    class FakeDoc:
        def __init__(self, *a):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            time.sleep(0.05)

        def __getitem__(self, i):
            return self

        def get_size(self):
            return (100.0, 100.0)

        def render(self, scale):
            return self

        def to_pil(self):
            return Image.new("RGB", (20, 20), "white")

        def close(self):
            with lock:
                live[0] -= 1

    monkeypatch.setattr(sources.pdfium, "PdfDocument", FakeDoc)
    page = sources.Page("x", "x p1", tmp_path / "a.pdf", 0)
    ts = [threading.Thread(target=sources.load_page, args=(page,)) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak[0] == 1


# ---- I5: PDF pixel cap ----------------------------------------------------------------
def test_huge_pdf_page_is_rendered_within_the_pixel_cap(tmp_path, monkeypatch):
    seen = {}

    class Page:
        def get_size(self):
            return (6480.0, 6480.0)          # 90 in square at 72 dpi

        def render(self, scale):
            seen["scale"] = scale
            n = int(6480 * scale)
            return type("B", (), {"to_pil": lambda s: Image.new("RGB", (n, n))})()

    class Doc:
        def __init__(self, *a): pass
        def __getitem__(self, i): return Page()
        def close(self): pass

    monkeypatch.setattr(sources.pdfium, "PdfDocument", Doc)
    img = sources.load_page(sources.Page("x", "x p1", tmp_path / "a.pdf", 0))
    assert img.shape[0] * img.shape[1] <= sources.imageio.MAX_PIXELS


# ---- I6 -----------------------------------------------------------------------------
def test_export_checks_every_page_before_writing_anything(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    ids = [p.id for p in pages]
    sess.set_recipe(ids[1], Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})]))
    ws = tmp_path / "out"
    st = _wait(sess.jobs, sess.export_pages(ids, ws, "images"))
    assert st.state == "error" and "neural" in st.error
    assert list(ws.rglob("*.png")) == []


def test_a_job_that_finished_its_work_is_done_even_if_cancel_arrived_last():
    jm = J.JobManager()
    got = threading.Event()

    def fn(progress, cancel):
        got.set()
        time.sleep(0.2)
        return "written"

    jid = jm.submit(fn)
    got.wait(5)
    jm.cancel(jid)
    st = _wait(jm, jid)
    assert st.state == "done" and st.result == "written"


# ---- I7 --------------------------------------------------------------------------------------
def test_workspace_spelled_with_other_case_is_still_the_originals_folder(tmp_path):
    d = tmp_path / "Scans"
    d.mkdir()
    (d / "a.png").write_bytes(b"x")
    probe = tmp_path / "sCANS"
    if not probe.exists():
        pytest.skip("case-sensitive filesystem")
    with pytest.raises(project.UnsafeWorkspace):
        project.validate_workspace(probe, [d / "a.png"])


def test_workspace_in_other_unicode_form_is_rejected(tmp_path):
    nfc = unicodedata.normalize("NFC", "Inventário")
    nfd = unicodedata.normalize("NFD", "Inventário")
    d = tmp_path / nfc
    d.mkdir()
    (d / "a.png").write_bytes(b"x")
    with pytest.raises(project.UnsafeWorkspace):
        project.validate_workspace(tmp_path / nfd, [d / "a.png"])


# ---- I3 (core) ---------------------------------------------------------------------------------------
def test_changing_the_crop_drops_that_pages_own_pairing(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    v = np.zeros((10, 10, 3), np.uint8)
    sess.pairings[pages[0].id] = S.PairResult(pages[1].id, None, None, v, v, None)
    sess.set_crop(pages[0].id, (0, 0, 50, 50))
    assert pages[0].id not in sess.pairings


def test_unpair_removes_the_pairing(sess, tmp_path):
    pages = sess.open(_folder(tmp_path))
    v = np.zeros((10, 10, 3), np.uint8)
    sess.pairings[pages[0].id] = S.PairResult(pages[1].id, None, None, v, v, None)
    sess.unpair(pages[0].id)
    assert pages[0].id not in sess.pairings
    sess.unpair(pages[0].id)          # idempotent


# ---- I5: bounded raw cache --------------------------------------------------------------------
def test_raw_cache_in_memory_is_bounded(sess):
    for i in range(6):
        sess._raw_put(f"k{i}", np.zeros((10, 10), np.float32))
    assert len(sess._raw) <= S.RAW_IN_MEMORY
    assert sess._raw_get("k0") is not None          # evicted from memory, still on disk


def test_old_raw_files_and_stale_temp_are_pruned_at_start(tmp_path, tmp_cache, monkeypatch):
    from palimpsest.core import paths
    monkeypatch.setattr(S, "RAW_DISK_BUDGET", 3000)
    d = paths.cache_dir() / "neural_raw"
    d.mkdir(parents=True)
    for i in range(5):
        f = d / f"old{i}.npy"
        np.save(f, np.zeros(200, np.float32))              # ~1 KB each
        import os
        os.utime(f, (1000 + i, 1000 + i))
    tmp = paths.cache_dir() / "neural_tmp"
    tmp.mkdir()
    (tmp / "leftover_in.npy").write_bytes(b"x")
    s = S.Session(weights_dir=tmp_path / "w")
    try:
        left = sorted(p.name for p in d.glob("*.npy"))
        assert 0 < len(left) < 5 and "old4.npy" in left and "old0.npy" not in left
        assert list(tmp.glob("*")) == []
    finally:
        s.close()
