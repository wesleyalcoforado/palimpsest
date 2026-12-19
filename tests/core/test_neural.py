import threading
import time

import numpy as np
import pytest

from importlib.util import find_spec

from palimpsest.core import neural
from palimpsest.core.recipe import Recipe, Step


# The worker really runs a (tiny) model, so these need torch: `uv sync --group neural`.
pytestmark = pytest.mark.skipif(any(find_spec(m) is None for m in ("torch", "einops", "vit_pytorch")),
                                reason="needs the neural group: uv sync --group neural")


@pytest.fixture(autouse=True)
def tiny_model(monkeypatch, tmp_cache):
    monkeypatch.setenv("PALIMPSEST_TINY_MODEL", "1")


def _img(h, w):
    return np.random.default_rng(0).integers(0, 255, (h, w, 3), dtype=np.uint8)


def _run(img, **kw):
    return neural.run_raw(img, checkpoint=None, device="cpu",
                          progress=kw.pop("progress", lambda f: None),
                          cancel=kw.pop("cancel", threading.Event()), **kw)


@pytest.mark.parametrize("shape", [(80, 100), (256, 256), (300, 513)])
def test_output_shape_matches_input_including_smaller_than_tile(shape):
    raw = _run(_img(*shape))
    assert raw.shape == shape and raw.dtype == np.float32
    assert 0.0 <= raw.min() and raw.max() <= 1.0


def test_progress_reaches_1_0_and_is_monotonic():
    seen = []
    _run(_img(512, 512), batch=2, progress=seen.append)
    assert seen[-1] == 1.0 and seen == sorted(seen) and len(seen) >= 2


def test_cancel_terminates_worker_quickly_and_cleans_temp(tmp_cache):
    cancel = threading.Event()
    t = time.perf_counter()
    with pytest.raises(neural.Cancelled):
        _run(_img(1024, 1024), batch=1, cancel=cancel, progress=lambda f: cancel.set())
    assert time.perf_counter() - t < 20
    assert [p for p in (tmp_cache / "neural_tmp").glob("*")] == []


def test_worker_crash_raises_and_next_run_works(monkeypatch, tmp_cache):
    monkeypatch.setenv("PALIMPSEST_TEST_CRASH", "1")
    with pytest.raises(neural.NeuralWorkerCrashed):
        _run(_img(256, 256))
    monkeypatch.delenv("PALIMPSEST_TEST_CRASH")
    assert _run(_img(256, 256)).shape == (256, 256)
    assert [p for p in (tmp_cache / "neural_tmp").glob("*")] == []


def test_threshold_is_binary():
    out = neural.threshold(np.linspace(0, 1, 100, dtype=np.float32).reshape(10, 10), 0.5)
    assert out.dtype == np.uint8 and set(np.unique(out)) == {0, 255}


def test_cache_key_invariant_to_later_steps():
    r = Recipe([Step("a", "illumination", {"radius": 41}),
                Step("n", "docentr", {"checkpoint": "2018"}),
                Step("c", "despeckle", {"min_area": 12})])
    k = neural.cache_key("page1", r, "n", "2018")
    r.steps[2].params["min_area"] = 99
    assert neural.cache_key("page1", r, "n", "2018") == k
    r.steps[0].params["radius"] = 31
    assert neural.cache_key("page1", r, "n", "2018") != k
    assert neural.cache_key("page2", r, "n", "2018") != neural.cache_key("page1", r, "n", "2018")


def test_pick_device_is_known_value():
    assert neural.pick_device() in {"mps", "cpu"}


@pytest.mark.slow
def test_real_checkpoint_matches_docentr_infer(tmp_path, monkeypatch):
    """Guards the BGR/RGB-normalisation quirk against the reference script."""
    import subprocess
    from pathlib import Path

    import cv2

    ref = Path.home() / "code/DocEnTR"
    weights_file = ref / "weights/best-model_8_2018base_256_8.pt"
    sample = ref / "demo/degraded/2.png"
    if not (weights_file.exists() and sample.exists()):
        pytest.skip("reference checkpoint or sample not available")
    monkeypatch.delenv("PALIMPSEST_TINY_MODEL")
    subprocess.run([str(ref / ".venv/bin/python"), "infer.py", "--weights", str(weights_file),
                    "--input", str(sample), "--output", str(tmp_path), "--device", "cpu"],
                   cwd=ref, check=True, capture_output=True)
    theirs = cv2.imread(str(tmp_path / "2.png"), cv2.IMREAD_GRAYSCALE)
    raw = neural.run_raw(cv2.imread(str(sample)), weights_file, "cpu",
                         lambda f: None, threading.Event())
    ours = neural.threshold(raw)
    assert ours.shape == theirs.shape
    assert (ours != theirs).mean() < 0.005


def test_cache_key_ignores_threshold_of_the_neural_step():
    r = Recipe([Step("n", "docentr", {"checkpoint": "2018", "threshold": 0.5})])
    k = neural.cache_key("p", r, "n", "2018")
    r.steps[0].params["threshold"] = 0.3
    assert neural.cache_key("p", r, "n", "2018") == k


def test_pack_dir_is_searched_first_by_the_worker(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "einops.py").write_text("raise ImportError('einops came from the pack')\n")
    with pytest.raises(neural.NeuralError, match="came from the pack"):
        _run(_img(64, 64), pack_dir=pack)


def test_missing_pack_gives_a_clear_message(tmp_path):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "torch.py").write_text("raise ImportError('no torch here')\n")
    with pytest.raises(neural.NeuralError, match="neural pack"):
        _run(_img(64, 64), pack_dir=pack)
