"""numpy <-> QImage."""
import numpy as np
from PySide6.QtGui import QImage


def to_qimage(arr: np.ndarray) -> QImage:
    """Gray (HxW) or BGR (HxWx3) uint8 array -> detached QImage."""
    a = np.ascontiguousarray(arr)
    h, w = a.shape[:2]
    if a.ndim == 2:
        return QImage(a.data, w, h, w, QImage.Format_Grayscale8).copy()
    rgb = np.ascontiguousarray(a[..., ::-1])
    return QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
