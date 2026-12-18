# Spikes

## Spike A — Qt viewer on large images (2026-12-18)

**Question.** Is a Qt Widgets viewer (QGraphicsView) smooth enough on ~4300×3200 and 9000×6000
images, for zoom, pan and a before/after divider, or must we go to Qt Quick?

**Method.** `spikes/viewer/spike_viewer.py` (throwaway, deleted after). Real photo
`image00618.jpg` (4320×3240, decode 31 ms) and a 9000×6000 upscale. Three implementations:
one full-resolution `QGraphicsPixmapItem`; a `drawBackground` pyramid (visible rect only,
power-of-two levels); the pyramid with a draggable divider. 40-frame zoom (fit→100 %),
40-frame pan at 100 %, 40-frame divider drag; timing each `viewport().grab()` (forces a real
paint; checked pixel-exact against the source crop, mean abs diff 0.0).
Platform: macOS Apple Silicon, `QT_QPA_PLATFORM=offscreen` (software raster, viewport 1180×780).

**Result (ms per frame, worst of 40).**

| image | implementation | zoom | pan | divider |
|---|---|---|---|---|
| 4320×3240 | pixmap item | 0.5 | 0.3 | – |
| 4320×3240 | pyramid | 1.0 | 0.2 | – |
| 4320×3240 | pyramid + divider | 1.1 | 0.3 | 0.7 |
| 9000×6000 | pixmap item | 0.8 | 0.3 | – |
| 9000×6000 | pyramid | 0.9 | 0.2 | – |
| 9000×6000 | pyramid + divider | 1.2 | 0.3 | 1.0 |

**Not measured (be honest).** A visible on-screen window (compositing, input-event latency),
Retina 2× devicePixelRatio (≈4× the pixels; expected a few ms), and **Windows** at all.

**Decision gate (worst frame > 32 ms → Qt Quick): not triggered.** Use **Qt Widgets +
QGraphicsView**. Start with the simple pixmap item (as fast as the pyramid here, no extra
memory); the live preview is rendered at screen resolution anyway, the full-size image is
only swapped in for 100 % zoom. Keep the pyramid as a fallback if Retina/Windows testing
shows frames above ~16 ms. Divider mode: draw before/after in one view clipped at x.

## Spike B — packaging and the neural pack (2026-12-18, macOS Apple Silicon only)

**Method.** `spikes/packaging/app.py` (throwaway, deleted after): PySide6 + OpenCV + scikit-image
window + Sauvola, `multiprocessing` spawn worker that imports `torch` from an external folder.
PyInstaller 6, `--windowed --onedir`, torch excluded. Neural pack = `uv pip install --target`
of torch, einops, vit_pytorch==0.24.3, numpy<2.

**Results.**
- Bundle without torch: **266 MB** `.app`. Cold start to a Qt window and a Sauvola run: **1.8 s**
  total (Qt up in 0.85 s).
- Unsigned behaviour: PyInstaller ad-hoc signs the arm64 bundle; `spctl --assess` answers
  **rejected** (expected for unsigned/un-notarised). First launch needs the user to allow it
  in System Settings → Privacy & Security (README must say so). SmartScreen on Windows: **unverified**.
- **External torch loads in the frozen app.** The spawned worker, after `sys.path.insert(0, pack)`,
  imported torch 2.14.1 with `mps` available in 1.7 s. **Decision gate not triggered: no second
  executable is needed.** Two conditions found the hard way:
  1. PyInstaller only bundles stdlib modules the app itself imports; torch needs many more
     (`pickletools`, `unittest.mock`, …). Fix: pass every stdlib module torch/einops/vit_pytorch import
     as `--hidden-import` (231 modules; generate the list by importing them and filtering
     `sys.stdlib_module_names`). Task 14 must automate this.
  2. Anything sent back from the worker must be plain Python types (`torch.__version__` is a torch
     class and the parent cannot unpickle it).
- The app entry point must call `multiprocessing.freeze_support()` and guard with
  `if __name__ == "__main__":` — without the guard a spawn child re-runs the script (seen: the
  worker "crashed" until the guard was added).
- Neural pack size on disk: **641 MB** (torch + deps; checkpoint 275 MB each, separate).
- Neural inference, 4320×3240 page, base model, patch 8, batch 8: **MPS 10.2 s, worker peak RSS
  ≈ 1.0 GB; CPU 28.1 s, worker peak RSS ≈ 2.0 GB** (this Mac). Parent process adds the image
  (~42 MB BGR) plus the UI.

**Follow-ups for later tasks.** `neural.run_raw` needs a `pack_dir` argument forwarded to the
worker (Task 14); the worker is already exercised through `spawn`. Windows and Intel Macs:
unmeasured. Suggested minimum requirements (to confirm on other machines): 8 GB RAM, ~1.2 GB disk
for app + neural pack, +275 MB per checkpoint.
