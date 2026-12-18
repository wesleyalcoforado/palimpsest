"""Opening a folder of images or a PDF as a list of pages (read-only)."""
import hashlib
import math
import re
import threading
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium

from . import imageio, paths

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
PDF_DPI = 200
_PDFIUM_LOCK = threading.Lock()      # PDFium is not thread-safe: one call at a time, any thread


class EmptySet(Exception):
    pass


class UnreadableSource(Exception):
    pass


@dataclass(frozen=True)
class Page:
    id: str
    label: str
    source: Path
    index: "int | None" = None
    crop: "tuple | None" = None          # (x, y, w, h) in the oriented page's pixels
    orient: tuple = (0, False)           # (quarter turns clockwise, mirrored left-right first)


def _natural_key(name: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def _page_id(source: Path, index) -> str:
    """Includes size and mtime, so a file replaced in place gets new caches."""
    try:
        st = source.stat()
        stamp = f"{st.st_mtime_ns}|{st.st_size}"
    except OSError:
        stamp = "?"
    raw = f"{source.resolve()}|{index}|{stamp}".encode()
    return hashlib.sha1(raw).hexdigest()[:16]


def open_set(path: Path) -> "list[Page]":
    path = Path(path)
    if path.is_dir():
        files = sorted((f for f in path.iterdir()
                        if f.is_file() and f.suffix.lower() in IMAGE_EXT),
                       key=lambda f: _natural_key(f.name))
        if not files:
            raise EmptySet(f"no images in {path}")
        return [Page(_page_id(f, None), f.name, f, None) for f in files]
    if path.suffix.lower() == ".pdf":
        try:
            with _PDFIUM_LOCK:
                doc = pdfium.PdfDocument(str(path))
                n = len(doc)
                doc.close()
        except Exception as e:
            raise UnreadableSource(f"cannot read {path.name}: {e}") from e
        if n == 0:
            raise EmptySet(f"{path.name} has no pages")
        return [Page(_page_id(path, i), f"{path.stem} p{i + 1}", path, i) for i in range(n)]
    if path.is_file() and path.suffix.lower() in IMAGE_EXT:
        return [Page(_page_id(path, None), path.name, path, None)]
    raise UnreadableSource(f"unsupported source: {path}")


def _view_id(base: str, orient: tuple, crop: "tuple | None") -> str:
    o = "" if tuple(orient) == (0, False) else f"_o{orient[0]}{int(orient[1])}"
    c = "" if not crop else "_c" + "_".join(str(int(v)) for v in crop)
    return base + o + c


def with_orient(page: Page, orient: tuple) -> Page:
    """The same page turned/mirrored; the id changes so every cache stays correct."""
    orient = (int(orient[0]) % 4, bool(orient[1]))
    return replace(page, orient=orient, id=_view_id(page.id.split("_")[0], orient, page.crop))


def with_crop(page: Page, box: "tuple | None") -> Page:
    """The same page seen through a crop box; its id changes so caches stay correct."""
    crop = None if box is None else tuple(int(v) for v in box)
    return replace(page, crop=crop, id=_view_id(page.id.split("_")[0], page.orient, crop))


def apply_orient(img: np.ndarray, orient: tuple) -> np.ndarray:
    turns, mirrored = int(orient[0]) % 4, bool(orient[1])
    if mirrored:
        img = img[:, ::-1]
    if turns:
        img = np.rot90(img, -turns)             # clockwise
    return np.ascontiguousarray(img)


def _apply_crop(img: np.ndarray, box) -> np.ndarray:
    if not box:
        return img
    x, y, w, h = box
    H, W = img.shape[:2]
    x, y = max(0, min(x, W - 1)), max(0, min(y, H - 1))
    return img[y:min(H, y + h), x:min(W, x + w)]


def load_page(page: Page) -> np.ndarray:
    return _apply_crop(apply_orient(_load_uncropped(page), page.orient), page.crop)


def _load_uncropped(page: Page) -> np.ndarray:
    if page.index is None:
        return imageio.load_bgr(page.source)
    try:
        with _PDFIUM_LOCK:
            doc = pdfium.PdfDocument(str(page.source))
            try:
                pdf_page = doc[page.index]
                scale = PDF_DPI / 72
                w, h = pdf_page.get_size()
                if w * h * scale * scale > imageio.MAX_PIXELS:      # a 90-inch page would be 324 Mpx
                    scale = math.sqrt(imageio.MAX_PIXELS / (w * h)) * 0.99
                bitmap = pdf_page.render(scale=scale)
                return cv2.cvtColor(np.asarray(bitmap.to_pil().convert("RGB")), cv2.COLOR_RGB2BGR)
            finally:
                doc.close()
    except Exception as e:
        raise UnreadableSource(f"cannot render {page.label}: {e}") from e


def thumbnail(page: Page, size: int = 256) -> Path:
    out = paths.cache_dir() / "thumbs" / f"{page.id}_{size}.jpg"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    img = load_page(page)
    h, w = img.shape[:2]
    s = size / max(h, w)
    small = cv2.resize(img, (max(1, round(w * s)), max(1, round(h * s))),
                       interpolation=cv2.INTER_AREA)
    tmp = out.with_name(out.stem + ".part.jpg")
    cv2.imwrite(str(tmp), small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    tmp.rename(out)
    return out
