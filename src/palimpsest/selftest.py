"""`Palimpsest --selftest`: prove, without a window, that the neural worker can start
(in a frozen build this is what shows the external neural pack loads)."""
import os
import sys
import threading

import numpy as np

from .core import neural


def run(pack_dir=None) -> int:
    os.environ["PALIMPSEST_TINY_MODEL"] = "1"      # random tiny model: checks plumbing, not quality
    img = np.random.default_rng(0).integers(0, 255, (96, 96, 3), dtype=np.uint8)
    try:
        raw = neural.run_raw(img, None, "cpu", lambda f: None, threading.Event(), pack_dir=pack_dir)
    except Exception as e:
        print(f"neural FAILED: {e}")
        return 1
    print(f"neural ok: {raw.shape} {raw.dtype}")
    return 0


def main(argv) -> int:
    from .core import paths
    return run(paths.neural_pack_dir() if getattr(sys, "frozen", False) else None)
