import hashlib
import os

import pytest
from PIL import Image

from palimpsest.core import sources


def _img(p, size=(64, 48), color=(200, 200, 200)):
    Image.new("RGB", size, color).save(p)


def _tree_state(d):
    return sorted((str(p.relative_to(d)), p.stat().st_mtime_ns, p.stat().st_size)
                  for p in d.rglob("*"))


def test_natural_sort(tmp_path):
    for n in ("p2.png", "p10.png", "p1.png"):
        _img(tmp_path / n)
    pages = sources.open_set(tmp_path)
    assert [p.label for p in pages] == ["p1.png", "p2.png", "p10.png"]


def test_open_pdf_counts_pages(tmp_path):
    a, b = Image.new("RGB", (100, 80), "white"), Image.new("RGB", (100, 80), "black")
    pdf = tmp_path / "doc.pdf"
    a.save(pdf, save_all=True, append_images=[b])
    pages = sources.open_set(pdf)
    assert len(pages) == 2
    arr = sources.load_page(pages[1])
    assert arr.ndim == 3 and arr.mean() < 50  # black page


def test_empty_folder_raises_emptyset(tmp_path):
    with pytest.raises(sources.EmptySet):
        sources.open_set(tmp_path)


def test_unreadable_pdf_raises(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(sources.UnreadableSource):
        sources.open_set(bad)


def test_open_set_does_not_touch_source(tmp_path, tmp_cache):
    src = tmp_path / "src"
    src.mkdir()
    for n in ("a.png", "b.png"):
        _img(src / n)
    before = _tree_state(src)
    pages = sources.open_set(src)
    for p in pages:
        sources.thumbnail(p)
    assert _tree_state(src) == before


def test_unicode_and_space_filenames(tmp_path, tmp_cache):
    p = tmp_path / "São Paulo página 1.png"
    _img(p)
    pages = sources.open_set(tmp_path)
    assert pages[0].label == "São Paulo página 1.png"
    assert sources.thumbnail(pages[0]).exists()


def test_page_ids_unique_for_same_filename_in_different_sources(tmp_path):
    for d in ("x", "y"):
        (tmp_path / d).mkdir()
        _img(tmp_path / d / "p.png")
    a = sources.open_set(tmp_path / "x")[0]
    b = sources.open_set(tmp_path / "y")[0]
    assert a.id != b.id
