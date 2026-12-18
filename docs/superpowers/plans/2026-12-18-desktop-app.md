# Palimpsest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Palimpsest, a Python + PySide6 desktop app (macOS + Windows) that opens a folder/PDF of page images, lets the user stack cleanup filters per page with live (algorithmic) and on-demand (neural) results, pairs recto/verso for show-through removal, replicates recipes, and exports image/PDF/ZIP without touching originals.

**Architecture:** One Python program, two layers: `palimpsest.core` (filters, alignment, model, export, weights; **no Qt imports**, fully testable headless) and `palimpsest.ui` (PySide6; calls core only from background workers). Neural inference runs in a worker subprocess so it can be cancelled for real and cannot crash the window. Pixel data stays in memory as numpy arrays; no HTTP, no IPC protocol between UI and core.

**Tech Stack:** Python 3.10 (uv), numpy<2, OpenCV, scikit-image, scipy, Pillow, pypdfium2 (permissive; **not** PyMuPDF/AGPL), **PySide6** (LGPL; never PyQt6), platformdirs, pytest + pytest-qt (`QT_QPA_PLATFORM=offscreen`), torch + `vit_pytorch==0.24.3` (neural pack only), PyInstaller (one-folder mode).

**Spec:** `docs/superpowers/specs/2026-12-18-desktop-app-design.md` (read it first; §11b are author's calls).

**Name and layout:** the app is **Palimpsest**, in its own new repository `~/code/palimpsest` (created in Task 3, which also moves this spec and plan there). Source `src/palimpsest/{core,ui}/`, tests `tests/core/` and `tests/ui/`. The experiments stay in `~/code/showthrough` (`prep.py align.py separate2.py pipeline.py`) and `~/code/DocEnTR/infer.py`; reference only: port, don't import. Paths below are relative to `~/code/palimpsest`.

## Global Constraints

- Originals are never written, renamed or deleted; outputs only in a user-chosen workspace that is not, and does not contain, the originals' folder (spec §2, §4, §11b).
- Heavy work never runs on the UI thread; neural filters have no live preview, only **Apply** with progress and cancel (§2, §5).
- `palimpsest.core` never imports Qt (test-enforced).
- Show-through strength `k` default **0.25**, blur `sigma` default **3**; never auto-fitted (§7, §10).
- DocEnTr: base model (layers 6, heads 8, dim 768, mlp 2048), patch 8, tile 256, threshold 0.5; checkpoints 2012/2017/2018; **pixels stay BGR-order, normalised with RGB mean/std** (official-checkpoint quirk; do not convert).
- Weights download requires a stored click-to-acknowledge of CC BY-NC 4.0 + credit; source URL configurable; manual import supported; sha256 verified (§5, §9).
- v1 platforms: macOS Apple Silicon, Windows 10/11 x64 (Windows is unverified until tested on a real machine). CPU everywhere, MPS on Apple Silicon, CUDA not in v1 (§11b).
- Live algorithmic preview target ≈150 ms at screen resolution (§11b).
- Thumbnails/previews/neural cache live in the OS per-user cache dir; neural cache key = recipe steps up to and including the neural step (§11b).
- Builds are unsigned; README states expected OS warnings (§5).

## Review Focus

- EXIF-rotated phone photos: pages appear upright everywhere (thumbnail, preview, export).
- Non-RGB8 inputs (grayscale, RGBA, 16-bit PNG, CMYK JPEG, palette PNG) open and process without crashing.
- Very large images (≥ 12000 px a side) and images smaller than one 256 tile: no memory blow-up, no tiling error.
- Empty or hostile sets: folder with no images, PDF with zero/encrypted/non-image pages, unicode/space filenames, two sources with the same filename — clear error or unique output names, never overwrite.
- Cancel mid-job and a crashed neural worker mid-export: no partial output file left looking complete; UI shows an error and the next job still runs.

---

### Task 1: Spike A — Qt viewer on large images (throwaway)

**Files:** Create `spikes/viewer/` (throwaway, in `~/code/showthrough/spikes` until Task 3 creates the repo), `spikes.md`.

- [ ] **Step 1:** `uv` venv with PySide6; build a `QGraphicsView` showing two synchronised views (side by side) and a draggable-divider mode on a 4300×3200 and a 9000×6000 JPEG, using a downscaled pyramid (levels at 1, ½, ¼, …) chosen by zoom.
- [ ] **Step 2:** Measure frame time while wheel-zooming, panning and dragging the divider (paint timing in the view's `paintEvent`). Record average/worst ms and memory in `spikes.md`. **Decision gate:** if worst frame > 32 ms, repeat with Qt Quick (`QQuickPaintedItem`/`Image` with `sourceSize`) and pick the better; write the decision (Widgets vs Quick) in `spikes.md`. Tasks 11–13 follow that decision.
- [ ] **Step 3:** Commit in `showthrough`: `docs: spike A findings`.

### Task 2: Spike B — packaging and neural pack (throwaway)

**Files:** Create `spikes/packaging/`, extend `spikes.md`.

- [ ] **Step 1:** A minimal PySide6 + OpenCV + scikit-image app that opens a window and runs Sauvola on a file. Package with PyInstaller **one-folder** on macOS (and Windows if a machine is available; else write "unverified"). Record bundle size, cold start, unsigned Gatekeeper/SmartScreen behaviour. Try excluding unused Qt modules / using `PySide6-Essentials`.
- [ ] **Step 2:** Prove `multiprocessing` `spawn` works in the frozen app (`freeze_support()`), launching a worker that imports a `torch` placed in a user data dir (added to `sys.path` in the worker only). Record whether it loads. **Decision gate:** if the frozen worker cannot import an external torch, the neural worker ships as a second PyInstaller executable (downloaded as the neural pack) — write the decision; Task 7 and 14 follow it.
- [ ] **Step 3:** Record installed torch size and RAM at idle/under inference for the minimum-requirements doc. Commit `docs: spike B findings`; delete spike code afterwards.

### Task 3: Repository and scaffold

**Files:** Create `~/code/palimpsest/` (`git init`), `pyproject.toml`, `src/palimpsest/__init__.py`, `src/palimpsest/core/__init__.py`, `src/palimpsest/ui/__init__.py`, `tests/conftest.py`, `.gitignore`, `README.md` (stub); move spec and plan (and `spikes.md`) to `docs/…`.

**Produces:** `palimpsest.core.paths.cache_dir() -> Path` (per-user OS cache via `platformdirs`); fixtures `tmp_cache` (monkeypatches `cache_dir`) and `sample_page(tmp_path) -> Path` (synthetic 800×600 page: gradient paper, dark text-like strokes).

- [ ] **Step 1:** Tests: `test_cache_dir_exists_and_is_not_cwd`; `test_core_does_not_import_qt` (imports every `palimpsest.core` module in a subprocess and asserts `PySide6` not in `sys.modules`).
- [ ] **Step 2:** Create the repo, `uv venv --python 3.10`, install deps (torch excluded), run `pytest`, commit.

### Task 4: Image loading, sources, thumbnails

**Files:** Create `core/imageio.py`, `core/sources.py`; tests `tests/core/test_imageio.py`, `tests/core/test_sources.py`.

**Produces:**
- `imageio.load_bgr(path_or_pil) -> np.ndarray[uint8, HxWx3 BGR]`: applies EXIF orientation; converts gray/RGBA/16-bit/CMYK/palette to 8-bit BGR; raises `ImageTooLarge` above 300 Mpx.
- `sources.Page` dataclass `(id: str, label: str, source: Path, index: int|None)`; `sources.open_set(path: Path) -> list[Page]` (folder: natural-sorted jpg/jpeg/png/tif/tiff/webp; PDF: one Page per page via pypdfium2, rasterised at 200 dpi on demand); `sources.load_page(page) -> np.ndarray`; `sources.thumbnail(page, size=256) -> Path` (cached JPEG in `cache_dir()`).
- `sources.EmptySet`, `sources.UnreadableSource` exceptions.

- [ ] **Step 1:** Tests: `test_exif_rotation_applied`; `test_modes_load[L|RGBA|I;16|CMYK|P]` all return `(h,w,3) uint8`; `test_natural_sort` (`p2,p10,p1` → `p1,p2,p10`); `test_open_pdf_counts_pages`; `test_empty_folder_raises_emptyset`; `test_encrypted_pdf_raises_unreadable`; `test_open_set_does_not_touch_source` (listing and mtimes identical after `open_set` + `thumbnail`); `test_unicode_and_space_filenames`.
- [ ] **Step 2:** Run (fail), implement, run (pass), commit.

### Task 5: Recipe model and algorithmic filters

**Files:** Create `core/recipe.py`, `core/filters.py`; tests `tests/core/test_recipe.py`, `tests/core/test_algorithmic.py`.

**Produces:**
- `recipe.Step(id: str, kind: str, params: dict, enabled: bool=True)`; `recipe.Recipe(steps: list[Step])` with `to_json()/from_json()`, `prefix_key(upto_step_id) -> str` (stable hash of enabled steps up to and including that step).
- `filters.REGISTRY: dict[str, FilterSpec]`, `FilterSpec(kind, family: "algorithmic"|"neural"|"pair", defaults: dict, fn)`; algorithmic `fn(img: np.ndarray, params: dict, scale: float) -> np.ndarray`. Kinds: `illumination` (`radius`=41), `sauvola` (`window`=51, `k`=0.2), `otsu`, `adaptive` (`block`=51, `c`=10), `despeckle` (`min_area`=12). Pixel-size params are in full-resolution pixels and multiplied by `scale`.
- `recipe.apply(recipe, img, scale=1.0, upto=None) -> np.ndarray` (skips disabled steps; neural and pair steps are skipped here and handled by Tasks 6–8).

- [ ] **Step 1:** Tests: `test_sauvola_separates_text_from_gradient_paper` (output only {0,255}; ≥95 % of stroke pixels black, ≥99 % of paper white); `test_disabled_step_skipped`; `test_json_roundtrip_equal`; `test_prefix_key_ignores_later_steps_and_changes_with_earlier`; `test_params_scale_with_preview_scale` (half-scale Sauvola differs from full-res after upsampling by mean abs < 8).
- [ ] **Step 2:** Run (fail), implement (scikit-image `threshold_sauvola`, OpenCV for the rest), run (pass), commit.

### Task 6: Live preview renderer

**Files:** Create `core/preview.py`; test `tests/core/test_preview.py`.

**Produces:** `preview.render(page: Page, recipe: Recipe, max_side: int, neural_raw: np.ndarray|None=None) -> PreviewResult(image: np.ndarray, pending_neural: bool)` — downscales the page to `max_side`, applies algorithmic steps with `scale = max_side/long_side`; a neural step uses `neural_raw` (resized) if given, else is skipped and `pending_neural=True`. In-memory LRU cache keyed by `(page.id, recipe key, max_side)`.

- [ ] **Step 1:** Tests: `test_second_call_hits_cache` (spy on filter fn); `test_1600px_sauvola_under_budget` (`@pytest.mark.perf`, < 150 ms after warm-up); `test_neural_step_without_raw_flags_pending`.
- [ ] **Step 2:** Implement, run, commit.

### Task 7: Weights manager and neural worker

**Files:** Create `core/weights.py`, `core/neural/{__init__,model,worker}.py`, `core/neural/weights_manifest.json`; tests `tests/core/test_weights.py`, `tests/core/test_neural.py`. (If Spike B chose a second executable, `worker.py` is that executable's entry point; signatures unchanged.)

**Produces:**
- `weights.Manager(dir: Path, source_base_url: str)`; `.acknowledged() -> bool`, `.acknowledge()`, `.status(name) -> "missing"|"ready"`, `.download(name, progress: Callable[[float],None], cancel: threading.Event) -> Path` (raises `AckRequired`, `ChecksumMismatch`, `Cancelled`; writes `.part`, renames only after sha256 passes), `.import_file(name, path) -> Path` (verifies sha256). Checkpoints `best-model_8_{2012,2017,2018}base_256_8.pt`; sha256 values computed by the engineer from `~/code/DocEnTR/weights/` into the manifest.
- `neural.run_raw(img_bgr: np.ndarray, checkpoint: Path, device: str, progress: Callable[[float],None], cancel: threading.Event, batch: int=8) -> np.ndarray[float32 HxW in 0..1]` — starts the worker subprocess (`multiprocessing` spawn; image passed through a temp `.npy` in `cache_dir()`), relays progress, `cancel.set()` terminates the worker and deletes temp files (raises `Cancelled`); a worker crash raises `NeuralWorkerCrashed`. `neural.threshold(raw, t=0.5) -> np.ndarray[uint8]`; `neural.pick_device() -> "mps"|"cpu"`; `neural.cache_key(page_id, recipe, step_id, checkpoint_name) -> str` (uses `Recipe.prefix_key`). Pads to multiples of 256 (images smaller than 256 included), unpads on return.

- [ ] **Step 1:** Weights tests (local HTTP server fixture): `test_download_requires_ack`; `test_checksum_mismatch_deletes_part_and_raises`; `test_cancel_leaves_no_final_file`; `test_import_file_verifies_hash`; `test_source_url_configurable`.
- [ ] **Step 2:** Neural tests with a tiny randomly initialised model injected via an env-selected test loader: `test_output_shape_matches_input_including_100x80`; `test_cancel_terminates_worker_quickly_and_cleans_temp`; `test_worker_crash_raises_and_next_run_works`; `test_progress_reaches_1_0`; `test_threshold_is_binary`; `test_cache_key_invariant_to_later_steps`. One `@pytest.mark.slow` test runs the real 2018 checkpoint on a sample and asserts equality with `~/code/DocEnTR/infer.py` output (BGR quirk guard).
- [ ] **Step 3:** Implement (port `build_model/binarize` from `infer.py`; vendor model code under `core/neural/third_party/docentr/` with the CC BY-NC notice), run, commit.

### Task 8: Recto/verso module (crop, align, remove)

**Files:** Create `core/pair/{crop,align,separate}.py`; tests `tests/core/test_pair.py`.

**Produces:**
- `crop.sheet(img) -> np.ndarray` (Otsu + largest component, as `prep.py`); `crop.spread_half(img, side: "left"|"right", gutter_x: int|None=None) -> tuple[np.ndarray, int]` (auto gutter = darkest column in 42–58 % width when `gutter_x` is None; returns the gutter used for UI correction).
- `align.align(recto, verso) -> tuple[np.ndarray, AlignInfo]` (mirror verso, ECC homography on a pyramid, then DIS flow; port of `align.py`); `AlignInfo(ncc_before, ncc_homography, ncc_final, max_flow_px, doubtful: bool)` with `doubtful = ncc_final < 0.7 or max_flow_px > 0.05*max(h,w)` (author's call; covers the uninvestigated 205 px flow).
- `separate.remove(recto, verso_aligned, k=0.25, sigma=3) -> np.ndarray` (port of `separate2.fit_and_clean`, **without** auto-fit); `align.overlay(recto, verso_aligned) -> np.ndarray`.

- [ ] **Step 1:** Synthetic fixtures: text image `R`; verso `V`; observed recto `R + 0.25·blur(mirror(V))`; verso warped by homography + smooth flow and mirrored. Tests: `test_align_recovers_warp` (`ncc_final > 0.8` and `> ncc_before`); `test_remove_reduces_ghost_keeps_ink` (ghost-region energy drops ≥ 50 %; ink darkness change < 10 %); `test_remove_default_k_is_025`; `test_no_autofit_symbol`; `test_unrelated_images_flagged_doubtful`; `test_spread_half_left_right_and_manual_gutter`; `test_sheet_crop_dark_background`.
- [ ] **Step 2:** Implement by porting the prototypes; run; commit.

### Task 9: Session facade and jobs

**Files:** Create `core/jobs.py`, `core/session.py`; tests `tests/core/test_session.py`.

**Produces:** `jobs.JobManager` (one worker thread, FIFO; `submit(fn: Callable[[Progress, Event], T], on_update) -> job_id`, `cancel(job_id)`; states `queued|running|done|error|cancelled`; errors captured, never raised into the caller). `session.Session` facade (the only thing the UI imports from core): `open(path) -> list[Page]`, `thumbnail(page_id)`, `preview(page_id, recipe, max_side) -> PreviewResult`, `run_neural(page_id, recipe, step_id, on_update) -> job_id` (stores raw in memory + disk cache by `neural.cache_key`), `pair(recto_id, verso_id, verso_side, gutter_x=None) -> PairResult(overlay, info)`, `replicate(recipe, page_ids) -> Recipe copies (steps+params only, no pairing)`, `run_batch(page_ids, recipe, on_update) -> job_id` (result includes `skipped_unpaired: list[page_id]`), `export_*` (Task 10), `weights: Manager`.

- [ ] **Step 1:** Tests: `test_job_error_is_reported_not_raised`; `test_cancel_running_job`; `test_batch_skips_showthrough_on_unpaired_page_and_reports_it`; `test_replicate_copies_steps_not_pairing`; `test_neural_raw_cached_threshold_change_does_not_rerun`; `test_session_never_writes_next_to_originals`.
- [ ] **Step 2:** Implement, run, commit.

### Task 10: Export and workspace

**Files:** Create `core/export.py`, `core/project.py`; tests `tests/core/test_export.py`, `tests/core/test_project.py`.

**Produces:** `project.validate_workspace(workspace: Path, originals: list[Path])` (raises `UnsafeWorkspace` if equal/contains/inside any originals' folder); `project.save(workspace, state)` / `project.load(workspace)` (JSON: recipes per page id, pairings, source path; writes only inside workspace); `export.render_full(page, recipe, neural_raw) -> np.ndarray`; `export.image(arr, dest_dir, name, fmt) -> Path`, `export.pdf(paths, dest) -> Path` (Pillow, 1-bit pages saved as mode "1"), `export.zip(paths, dest) -> Path`; all write to `*.part` then rename; name collisions get ` (2)`, never overwrite. Session gains `export_image/export_pdf/export_zip`.

- [ ] **Step 1:** Tests: `test_workspace_equal_contains_inside_originals_rejected` (three cases); `test_pdf_has_one_page_per_input_in_order`; `test_zip_names_unique` (two sources named `p.png`); `test_no_part_file_after_failure`; `test_originals_untouched_after_full_export` (checksums); `test_project_roundtrip`.
- [ ] **Step 2:** Implement, run, commit.

### Task 11: UI shell and Library screen

**Files:** Create `ui/app.py`, `ui/main_window.py`, `ui/library.py`, `ui/workers.py`, `ui/theme.py`; tests `tests/ui/test_library.py`.

**Produces:** `ui.workers.run_in_background(fn, on_done, on_error, on_progress=None) -> Handle(cancel())` (QRunnable bridging to Qt signals; results delivered on the UI thread); `ui.theme.apply(app)` (minimal modern stylesheet, light/dark by system); `LibraryView` (thumbnail grid loaded lazily, multi-select, mark pair, open folder/PDF via `QFileDialog`, double-click → Editor, Esc back); `MainWindow` with a `QStackedWidget` (Library, Editor); `python -m palimpsest` launches.

- [ ] **Step 1:** pytest-qt tests with a fake `Session`: `test_grid_shows_one_item_per_page`; `test_multiselect_count`; `test_double_click_emits_open_page`; `test_empty_set_shows_message`; `test_ui_thread_not_blocked_while_open` (slow fake `open`; event loop still processes).
- [ ] **Step 2:** Implement; manual check with a real folder; commit.

### Task 12: Editor — viewer, compare modes, recipe panel

**Files:** Create `ui/editor.py`, `ui/page_view.py`, `ui/compare.py`, `ui/recipe_panel.py`; tests under `tests/ui/`. (Widgets vs Qt Quick follows Task 1's decision.)

**Behaviour:** Layout per spec §7. `CompareView` modes `side_by_side | divider` with shared zoom/pan, fit / 100 %. Recipe panel: add/remove/reorder/enable steps; sliders from `REGISTRY` defaults. Slider drag → debounced render: one job in flight, latest wins, low-resolution first then full-size after 300 ms idle. Neural step shows **Apply** (no preview before it), progress bar, Cancel; after done, the threshold slider re-renders from the cached raw.

- [ ] **Step 1:** Tests: `test_divider_and_side_by_side_share_transform`; `test_reorder_step_triggers_one_render`; `test_rapid_slider_changes_final_value_wins_one_in_flight`; `test_neural_step_never_previews_before_apply`; `test_cancel_button_cancels_job`.
- [ ] **Step 2:** Implement; manual smoothness check against Task 1's numbers on the 4300×3200 sample; commit.

### Task 13: Pairing, replication, export, weights dialog, About

**Files:** Create `ui/pair_dialog.py`, `ui/export_dialog.py`, `ui/weights_dialog.py`, `ui/about.py`; tests.

**Behaviour:** Pair dialog: choose left/right page of a spread, gutter correction, overlay + `AlignInfo`, visible warning when `doubtful`; `k`/`sigma` sliders only on paired pages. "Apply recipe to selection/all" → `run_batch` then a summary listing skipped pages. Export dialog: image / PDF / ZIP, workspace chooser (shows `UnsafeWorkspace` text), progress. Weights dialog: CC BY-NC 4.0 text + DocEnTr credit, checkbox + "Acknowledge and download", progress/cancel, "Import file…". About carries the credit.

- [ ] **Step 1:** Tests: `test_download_button_disabled_until_acknowledged`; `test_doubtful_alignment_shows_warning`; `test_batch_summary_lists_skipped_pages`; `test_unsafe_workspace_shows_error_and_does_not_export`.
- [ ] **Step 2:** Implement; commit.

### Task 14: Packaging, README, requirements

**Files:** Create `packaging/{palimpsest.spec, build_macos.sh, build_windows.ps1}`, `README.md`, `docs/requirements.md`.

- [ ] **Step 1:** PyInstaller one-folder build without torch (per Spike B); neural pack (torch + vit_pytorch, or the second executable) published as a release asset, downloaded and sha256-verified on first neural use via `weights.Manager`.
- [ ] **Step 2:** Build unsigned macOS `.app` (zipped) and the Windows folder + Inno Setup installer; run the manual checklist on each: open folder, open PDF, live preview, neural Apply + cancel, pair, replicate, export PDF/ZIP, originals' checksums unchanged.
- [ ] **Step 3:** README (install, expected Gatekeeper/SmartScreen warnings and how to proceed, weights licence + hosting note, LGPL note for PySide6) and `requirements.md` with RAM/disk numbers from Spike B and the checklist. Commit.

---

## Self-review notes

- Spec coverage: open folder/PDF (4, 11); recipes, algorithmic live (5, 6, 12); neural Apply/cancel/cache (7, 9, 12); recto/verso incl. crop, alignment check, doubtful alignment (8, 13); export, replicate, never-touch-originals, workspace rule (9, 10, 13); compare modes (12); weights ack/download/import/About (7, 13); spikes (1–2); packaging, unsigned, requirements (14).
- Owner action, not a task: confirm with the DocEnTr authors that the checkpoints may be hosted from this project's GitHub releases; it gates only publishing in Task 14 (source URL is configurable meanwhile).
- Windows is "unverified" in all docs until a real Windows machine runs Task 14's checklist.
