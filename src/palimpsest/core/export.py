"""Writing results. Every write goes to a .part file first and never overwrites."""
import re
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import pipeline, sources
from .recipe import Recipe
from .sources import Page

_EXT = {"png": ".png", "jpg": ".jpg", "jpeg": ".jpg", "tif": ".tif", "tiff": ".tif"}


def _clean(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "page"


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    n = 2
    while True:
        cand = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not cand.exists():
            return cand
        n += 1


def render_full(page: Page, recipe: Recipe, neural_raw: "np.ndarray | None" = None,
                verso_aligned: "np.ndarray | None" = None) -> np.ndarray:
    return pipeline.run(sources.load_page(page), recipe, 1.0,
                        neural_raw=neural_raw, verso_aligned=verso_aligned).image


def image(arr: np.ndarray, dest_dir: Path, name: str, fmt: str = "png") -> Path:
    ext = _EXT[fmt.lower()]
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    final = _unique(dest_dir / (_clean(name) + ext))
    part = final.with_name(final.name + ".part")
    ok, buf = cv2.imencode(ext, arr)           # imencode: unicode-safe on Windows
    if not ok:
        raise RuntimeError(f"could not encode {final.name}")
    try:
        part.write_bytes(buf.tobytes())
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)
    return final


def publish(src: Path, dest_dir: Path) -> Path:
    """Move a finished file into dest_dir under a name that is not taken (never overwrites)."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    final = _unique(dest_dir / Path(src).name)
    Path(src).replace(final)
    return final


def _pdf_page(path: Path) -> Image.Image:
    img = Image.open(path)
    img.load()
    if img.mode in ("L", "LA", "P", "1"):
        g = img.convert("L")
        vals = np.unique(np.asarray(g))
        return g.convert("1") if set(vals.tolist()) <= {0, 255} else g
    return img.convert("RGB")


def pdf(paths: "list[Path]", dest: Path) -> Path:
    if not paths:
        raise ValueError("nothing to export")
    final = _unique(Path(dest))
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(final.name + ".part")
    pages = [_pdf_page(Path(p)) for p in paths]
    try:
        pages[0].save(part, "PDF", save_all=True, append_images=pages[1:], resolution=200.0)
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)
    return final


def zip(paths: "list[Path]", dest: Path) -> Path:      # noqa: A001  (module API name)
    final = _unique(Path(dest))
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(final.name + ".part")
    used: "set[str]" = set()
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in map(Path, paths):
                arc, n = p.name, 2
                while arc in used:
                    arc = f"{p.stem} ({n}){p.suffix}"
                    n += 1
                used.add(arc)
                zf.write(p, arc)
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)
    return final
