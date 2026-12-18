# Palimpsest — desktop app for visual document-image cleanup — design

Status: draft for approval. Date: 2026-12-18.
Location note: placed in `~/code/showthrough/` (the front/back experiments) as a
sensible home; the app itself may become its own repository (builder's call).

## 1. Intent and why

The owner works with photographed and scanned historical manuscripts (examples:
1868 and 1793 inventory pages) whose ink has bled through the paper. Over the
last sessions they cleaned such pages from the command line: crop the sheet,
align the verso to the recto, subtract show-through, then binarise with a neural
model (DocEnTr, from `~/code/DocEnTR`). What hurt was *iteration*: the good value
of a parameter (`k`) was found only by eye, on a zoomed crop, by stitching
comparison images by hand, and every change meant re-running a script.

The app replaces that loop with a visual one: open a folder or PDF, pick a page,
stack filters, tweak parameters, see before/after instantly, then apply the same
recipe to the whole set and export. It is for people who clean manuscript images,
not only the owner; the owner does not know what computers those people have.

## 2. Goals

- Open a **folder of images or a PDF** and show every page as a thumbnail grid.
- Per page: build a **recipe** (an ordered list of filters with adjustable
  parameters) and see the result against the original.
- **Algorithmic filters** (Sauvola and similar) respond live while a control is dragged.
- **Neural filters** (heavier) run only when the user presses **Apply**, in the
  background, with progress and cancel. No live preview for them.
- **Recto/verso cleanup:** the user selects a bled-through page and its other
  side; the app aligns them and applies show-through removal when useful.
- **Export:** one image; the whole set as a **single PDF**; the whole set as a
  **ZIP** of images. **Replicate** a recipe to all or selected pages.
- **Originals are never modified.** Outputs go to a separate location chosen by the user.
- **Minimalist, easy-to-navigate interface** that feels fluid and modern.
- Runs on **macOS and Windows** (Linux if it comes cheap).

## 3. Non-goals (v1)

- OCR / transcription, manual retouching or painting tools.
- Training or fine-tuning models inside the app.
- Cloud processing, accounts, mobile, web version.
- Guaranteeing quality on arbitrary documents. Results vary by document (see §10).

## 4. Anti-goals (failure even if it technically works)

- The window freezes or stutters while anything heavy runs.
- Any write to, or overwrite of, an original image.
- A filter silently erasing real ink without the user being able to see and undo it.
- Someone who needs only the lightweight filters being forced through a multi-GB install.

## 5. Constraints and decisions made by the owner

- **Engine stays in Python** (OpenCV, PyTorch). Rewriting in Rust/Burn or
  LibTorch was considered and declined for now.
- **Whole app in Python with a PySide6 (Qt) UI**, one program. (Changed on
  2026-12-18 from Flutter + separate engine, by the owner, to get the simplest
  packaging and no inter-process protocol. Rust + gpui, reusing the owner's
  `~/code/marginalia`, was considered and declined.) PySide6 only: it is LGPL;
  PyQt6 is GPL and is not to be used.
- **Hardware unknown:** the app must work on **CPU only** and use a GPU when
  present (MPS on Mac; CUDA on NVIDIA Windows machines). Minimum requirements
  are documented rather than guessed per user.
- **Distribution:** binaries and model weights hosted on GitHub; **weights are
  downloaded after install**, on demand.
- **The app is non-commercial.** Neural filters **ship in v1**. At the moment
  of downloading model weights the app shows the CC BY-NC 4.0 licence and the
  credit to the DocEnTr paper and authors, and the user must click to
  acknowledge before the download starts (the acknowledgement is stored; the
  credit stays visible in the app's About screen).
- **Code signing is deferred.** The owner intends to get an Apple Developer ID
  and a Windows signing certificate later, not before the first releases.
  Early builds are unsigned and the README must say what warnings to expect.
- **Layout: two screens** — Library (grid) → Editor (full screen), chosen by the
  owner from mock-ups. (Option A; an earlier assistant message wrongly assumed B.)
- **Compare modes**, as in Lightroom: side by side, or a draggable before/after divider.
- **Neural preview off** (owner's decision, to keep the UI responsive).

## 6. Approaches considered

| Decision | Chosen | Considered and not chosen |
|---|---|---|
| Engine | Python, in the same process as the UI (neural inference in a worker subprocess) | LibTorch (C++) — still needs a C shim for Flutter and a C++ rewrite of the OpenCV pipeline; Rust/Burn — its docs mark NdArray and LibTorch backends deprecated, ONNX operator coverage is limited, the model would need reimplementation; ONNX Runtime/tract — viable later, unverified for this model |
| UI | PySide6 (Qt) | Flutter + separate Python engine (prettier by default, but two toolchains and an IPC protocol; was the first choice); Rust + gpui reusing `~/code/marginalia` (best performance, still needs a Python bridge); Tauri/Electron (web UI; WebView differences or heavy runtime) |

The core/UI boundary (§8) is deliberately narrow so the neural backend can later
be swapped (ONNX, LibTorch, Burn) without touching the UI.

## 7. Behaviour (what the user sees)

**Library screen.** Grid of page thumbnails; open folder / PDF; select one or
many; mark two pages as a recto/verso pair; "apply recipe to selection / all";
export entry point. Double-click a page opens the Editor. Esc returns.

**Editor screen.** The page fills the window. Right-hand panel: the recipe (ordered
filters, each with its parameters, add/remove/reorder, enable/disable). Top bar:
back, previous/next page, compare mode toggle (side by side | divider), zoom to
fit / 100 %. Zoom and pan are synchronised between before and after.

**Filters in v1 (proposed, builder may trim):**
- Algorithmic: illumination/background correction, Sauvola, Otsu, adaptive
  threshold, small-speck removal.
- Neural: DocEnTr (base, patch 8), checkpoints trained for H-DIBCO 2012, 2017
  and 2018; selectable. The model's raw (pre-threshold) output is **cached** so
  the threshold control stays live without re-running the model (proposal).
- Recto/verso: sheet crop, alignment, show-through removal with strength `k` and
  blur `sigma`. Default `k` ≈ 0.25 (see §10); never auto-fitted.

**Recto/verso flow.** User pairs two pages. The app shows an alignment check
(overlay of the aligned verso on the recto) so the user can judge whether it
worked before trusting the removal. Removal is a normal recipe step and can be
disabled. If the verso is the left page of a two-page photograph, the user
indicates which page and the app crops it (auto-detecting the gutter is
proposed, with manual correction).

**Export.** Single image; all/selected pages as one PDF; all/selected pages as a
ZIP of images. Output always goes to a user-chosen folder separate from the originals.

**Persistence (proposal).** Recipes and pairings are saved in a small project
file kept beside the outputs, so a session can be reopened. Never inside or
next to the originals.

## 8. Architecture (the shape; details are the builder's)

One Python program with a hard internal boundary:

- **`core`** — filters, alignment, model inference, PDF rasterisation, export,
  weights. Pure Python, **no Qt imports** (enforced by a test), usable and
  testable without a window. Public surface: open set, list pages, render
  preview at a requested size and recipe, run a neural job (progress, cancel),
  run a batch, export, download/verify weights.
- **`ui`** — PySide6 screens, thumbnails, the comparison viewer. Calls `core`
  only through background workers, never on the UI thread. Pixel data stays in
  memory as arrays (no files or serialisation between the two).
- **Neural worker** — model inference runs in a separate subprocess so it can
  be cancelled for real and a native crash cannot take the window down. Its
  protocol is minimal (start, progress, result, cancel) and internal.
- Heavy work never runs on the UI thread. Live previews are rendered by `core`
  at screen resolution.

## 9. Distribution

- Releases per platform on GitHub.
- Proposal to validate: the installer carries the engine **without PyTorch**;
  PyTorch and model weights arrive as a downloadable "neural pack" the first
  time a neural filter is used, with checksum verification. (Measured: PyTorch
  installs at ~544 MB on the owner's Mac; each checkpoint is ~275 MB. Windows/CUDA
  sizes not measured.)
- A minimum-requirements document, not per-machine tuning.
- **Licensing:** DocEnTr and its checkpoints are published under CC BY-NC 4.0
  (non-commercial, attribution). The app is non-commercial and shows the licence
  and credit with a click-to-acknowledge step before downloading weights (§5).
  **Still open and unconfirmed:** whether the authors' terms allow the checkpoints
  to be hosted from this project's own GitHub releases; the checkpoints
  originally came from the authors' Google Drive. The acknowledgement dialog
  covers the *user's* obligations; it does not by itself grant that hosting
  right. Mitigation: the download source is configurable and weights can be
  imported from a file, so the app keeps working if the hosting location must
  change. DIBCO datasets have their own licences (the app does not ship them).
  Check licences of any PDF library chosen: PyMuPDF is AGPL (which obliges
  publishing the app's source if distributed, even non-commercially); pdfium
  bindings are permissive.

## 10. What the experiments taught us (evidence, not promises)

- 1868 pair (moderate bleed-through): the model alone already cleaned the page;
  front/back subtraction gave no clear gain and erased some real ink (a stain
  also present on the verso). Honest conclusion: it helps only some documents.
- 1793 pair (severe, both sides burned through): the model alone mixes ghosts
  with writing. Joint two-sided separation with `k` = 0.25 clearly sharpened
  lines; 0.4 started breaking real strokes; 0.7 (what the automatic fit chose)
  destroyed ink. **The automatic fit is unreliable; `k` is a user control.**
- Alignment: homography (ECC) then dense flow on blurred darkness maps; local
  agreement 0.82–0.93 on the hard pair. The 205 px flow displacement was
  investigated during implementation: the median was ~5 px and 98 % of the large
  values sat in the outer 10 % band (blank margins); on synthetic pairs that were
  already perfectly aligned the unconstrained flow also invented 50–75 px of
  motion and *raised* the NCC, so NCC after flow is not proof of a correct
  alignment. The app therefore smooths the flow more (σ 15 on the quarter-scale
  map), clamps it to 4 % of the long side, and judges doubt from the 99th
  percentile of the central region (threshold 3 % of the long side, or NCC < 0.7).
- Prototype code: `~/code/showthrough/{prep,align,separate2,pipeline}.py`;
  inference helper `~/code/DocEnTR/infer.py`. They are a starting point, not
  production code.
- Comparing the three checkpoints on two demo images was done by eye only.

## 11. Riskiest unknowns — spike these first

1. Smooth zoom/pan and the before/after divider in Qt (QGraphicsView with an
   image pyramid, else Qt Quick) on ~4300×3200 images and larger scans.
2. Latency of a live algorithmic preview (render → screen) while a slider is
   dragged.
3. Packaging the app (PyInstaller, one-folder mode) with and without PyTorch on
   macOS and Windows, running unsigned for now; loading a downloaded "neural
   pack" into the frozen app or into the worker subprocess.
4. Robustness of automatic recto/verso alignment across documents.
5. Licence confirmation for redistributing weights.

## 11b. Calls made by the design author (not decided by the owner — correct freely)

- **Storage.** Thumbnails, preview caches and cached neural raw outputs live in
  the operating system's per-user cache directory, never beside the originals.
  A session can start with no workspace chosen. The user picks a **workspace
  folder at the first save or export**; the project file and all outputs go
  there, and the app refuses a workspace that is, or contains, the originals' folder.
- **Platforms for v1.** macOS on Apple Silicon (Intel Macs only if the PyTorch
  version in use still supports them — builder to verify); Windows 10/11 x64;
  Windows on ARM and Linux are out of v1. Minimum RAM is measured by the builder
  during the spikes, not guessed here.
- **Accelerators for v1.** CPU everywhere; MPS on Apple Silicon. **CUDA is a
  later, optional download** (its PyTorch build is far larger), not a v1
  requirement. Neural jobs must therefore be usable on CPU: patch batching,
  progress and cancel are mandatory.
- **Performance budget (targets, to be confirmed by the spikes).** A live
  algorithmic preview at screen resolution should follow a slider within about
  150 ms; anything slower than that is rendered at lower resolution first and
  refined. Neural jobs have no latency target, only progress and cancel.
- **Recipe replication.** Replicating copies the filter steps and their
  parameters. Per-page choices (recto/verso pairing, which side of a two-page
  photo to crop) are *not* replicated. On a page with no pair, the
  show-through step is skipped and listed in a summary after the batch.
- **Failed or doubtful alignment.** The app shows the alignment overlay and the
  user decides; no manual landmark editing in v1.
- **Neural cache key.** The raw output is cached against the recipe steps up to
  and including the neural step. Reordering filters ahead of it, or changing
  them, invalidates the cache; filters after it do not.

## 12. Left to the builder

Widgets vs Qt Quick (author's lean: Widgets with a stylesheet, switch if the
viewer spike fails); image tiling/caching strategy; exact filter
parameters and defaults; thumbnail generation; project-file format; packaging
tool; Linux support; test strategy; UI visual design within "minimalist, modern".
