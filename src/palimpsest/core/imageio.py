"""Reading images into a uniform 8-bit BGR array. Never writes to the source."""
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 300_000_000


class ImageTooLarge(Exception):
    pass


def load_bgr(src) -> np.ndarray:
    """Load a path or PIL image as HxWx3 uint8 BGR, EXIF-upright."""
    if isinstance(src, (str, Path)):
        Image.MAX_IMAGE_PIXELS = None  # we enforce our own limit below
        img = Image.open(src)
    else:
        img = src
    if img.width * img.height > MAX_PIXELS:
        raise ImageTooLarge(f"{img.width}x{img.height} exceeds {MAX_PIXELS} pixels")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("I;16", "I;16B", "I;16L", "I"):
        arr = np.asarray(img).astype(np.float32)
        top = 65535.0 if arr.max() > 255 else 255.0
        img = Image.fromarray((arr / top * 255).astype(np.uint8), "L")
    elif img.mode == "RGBA" or img.mode == "LA" or img.mode == "PA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
        img = bg
    img = img.convert("RGB")
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
