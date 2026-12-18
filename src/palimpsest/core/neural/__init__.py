"""DocEnTr binarisation. The parent process never imports torch; inference
runs in a spawned worker so it can be cancelled and cannot crash the UI."""
import hashlib
import multiprocessing as mp
import platform
import sys
import threading
import uuid
from pathlib import Path
from typing import Callable

import numpy as np

from .. import paths
from ..recipe import Recipe
from ..weights import Cancelled  # one Cancelled for downloads and inference
from . import worker

__all__ = ["run_raw", "threshold", "pick_device", "cache_key",
           "Cancelled", "NeuralWorkerCrashed", "NeuralError"]


class NeuralError(Exception):
    pass


class NeuralWorkerCrashed(NeuralError):
    pass


def pick_device() -> str:
    """CPU everywhere; MPS on Apple Silicon (the worker falls back if unavailable)."""
    return "mps" if sys.platform == "darwin" and platform.machine() == "arm64" else "cpu"


def threshold(raw: np.ndarray, t: float = 0.5) -> np.ndarray:
    return np.where(raw > t, 255, 0).astype(np.uint8)


def cache_key(page_id: str, recipe: Recipe, step_id: str, checkpoint_name: str,
              extra: str = "") -> str:
    """`extra` carries anything outside the recipe that changes the model input (the pairing)."""
    payload = f"{page_id}|{recipe.prefix_key(step_id, ignore_in_last=('threshold',))}|{checkpoint_name}|{extra}"
    return hashlib.sha1(payload.encode()).hexdigest()[:16]


def run_raw(img_bgr: np.ndarray, checkpoint, device: str,
            progress: Callable[[float], None], cancel: threading.Event,
            batch: int = 8, pack_dir: "Path | None" = None) -> np.ndarray:
    """pack_dir: folder holding torch/einops/vit_pytorch when they are not installed
    next to the app (the downloaded "neural pack")."""
    tmp = paths.cache_dir() / "neural_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    job = uuid.uuid4().hex
    inp, out = tmp / f"{job}_in.npy", tmp / f"{job}_out.npy"
    np.save(inp, np.ascontiguousarray(img_bgr))
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=worker.run, daemon=True, args=(
        {"input": str(inp), "output": str(out), "device": device,
         "checkpoint": None if checkpoint is None else str(checkpoint), "batch": batch,
         "pack_dir": None if pack_dir is None else str(pack_dir)}, child))
    try:
        proc.start()
        child.close()
        while True:
            if cancel.is_set():
                raise Cancelled()
            if parent.poll(0.05):
                try:
                    kind, value = parent.recv()
                except EOFError:
                    raise NeuralWorkerCrashed("neural worker exited unexpectedly") from None
                if kind == "progress":
                    progress(float(value))
                elif kind == "done":
                    return np.load(out)
                else:
                    raise NeuralError(value)
            elif not proc.is_alive() and not parent.poll(0):
                raise NeuralWorkerCrashed(f"neural worker exited with code {proc.exitcode}")
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(5)
        inp.unlink(missing_ok=True)
        out.unlink(missing_ok=True)
