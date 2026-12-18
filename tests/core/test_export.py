import hashlib
import zipfile

import numpy as np
import pytest
from PIL import Image

from palimpsest.core import export, session as S
from palimpsest.core.recipe import Recipe, Step


def _png(path, value=200, size=(40, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.full((size[1], size[0]), value, np.uint8)).save(path)
    return path


def test_image_never_overwrites(tmp_path):
    a = export.image(np.zeros((5, 5), np.uint8), tmp_path, "page", "png")
    b = export.image(np.zeros((5, 5), np.uint8), tmp_path, "page", "png")
    assert a.name == "page.png" and b.name == "page (2).png" and a.exists() and b.exists()


def test_image_unicode_name(tmp_path):
    p = export.image(np.zeros((5, 5, 3), np.uint8), tmp_path, "São Paulo página", "png")
    assert p.exists() and Image.open(p).size == (5, 5)


def test_pdf_has_one_page_per_input_in_order(tmp_path):
    ps = [_png(tmp_path / f"{n}.png", v, (40 + i * 10, 30)) for i, (n, v) in enumerate([("a", 0), ("b", 255), ("c", 128)])]
    out = export.pdf(ps, tmp_path / "out.pdf")
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(out))
    assert len(doc) == 3
    w = [round(doc[i].get_size()[0]) for i in range(3)]
    assert w == sorted(w) and len(set(w)) == 3         # same order as the inputs (widths grow)
    doc.close()


def test_pdf_binary_pages_are_one_bit(tmp_path):
    arr = np.where(np.random.default_rng(0).random((60, 80)) > 0.5, 255, 0).astype(np.uint8)
    p = tmp_path / "bw.png"
    Image.fromarray(arr).save(p)
    out = export.pdf([p], tmp_path / "bw.pdf")
    assert out.stat().st_size < 20_000


def test_zip_names_unique(tmp_path):
    a = _png(tmp_path / "one" / "p.png", 10)
    b = _png(tmp_path / "two" / "p.png", 20)
    z = export.zip([a, b], tmp_path / "out.zip")
    names = zipfile.ZipFile(z).namelist()
    assert names == ["p.png", "p (2).png"]


def test_no_part_file_after_failure(tmp_path, monkeypatch):
    p = _png(tmp_path / "a.png")

    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(Image.Image, "save", boom)
    with pytest.raises(RuntimeError):
        export.pdf([p], tmp_path / "out.pdf")
    assert sorted(x.name for x in tmp_path.iterdir()) == ["a.png"]


def _digest(d):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.iterdir())}


@pytest.fixture
def sess(tmp_path, tmp_cache):
    s = S.Session(weights_dir=tmp_path / "weights")
    yield s
    s.close()


def _wait(sess, jid):
    import time
    for _ in range(2000):
        st = sess.jobs.get(jid)
        if st.state in ("done", "error", "cancelled"):
            return st
        time.sleep(0.01)
    raise AssertionError("timeout")


def test_originals_untouched_after_full_export_and_outputs_in_workspace(tmp_path, sess):
    orig = tmp_path / "scans"
    for i in range(3):
        _png(orig / f"p{i + 1}.png", 100 + i, (80, 60))
    before = _digest(orig)
    pages = sess.open(orig)
    r = Recipe([Step("s", "sauvola", {"window": 31, "k": 0.2})])
    sess.replicate(r, [p.id for p in pages])
    ws = tmp_path / "workspace"
    for kind in ("images", "pdf", "zip"):
        st = _wait(sess, sess.export_pages([p.id for p in pages], ws, kind))
        assert st.state == "done", st.error
    assert _digest(orig) == before
    assert (ws / "export.pdf").exists() and (ws / "export.zip").exists()
    assert len(list((ws / "images").glob("*.png"))) == 3
    assert not list(ws.rglob("*.part*"))


def test_export_into_originals_folder_is_refused(tmp_path, sess):
    orig = tmp_path / "scans"
    _png(orig / "p1.png")
    pages = sess.open(orig)
    st = _wait(sess, sess.export_pages([pages[0].id], orig, "pdf"))
    assert st.state == "error" and "workspace" in st.error.lower()
    assert [p.name for p in orig.iterdir()] == ["p1.png"]


def test_export_refuses_unapplied_neural_step(tmp_path, sess):
    orig = tmp_path / "scans"
    _png(orig / "p1.png")
    pages = sess.open(orig)
    sess.replicate(Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})]), [pages[0].id])
    st = _wait(sess, sess.export_pages([pages[0].id], tmp_path / "ws", "pdf"))
    assert st.state == "error" and "apply" in st.error.lower()
    assert not (tmp_path / "ws" / "export.pdf").exists()
