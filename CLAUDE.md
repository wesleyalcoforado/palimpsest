# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Palimpsest is a PySide6 desktop app for comparing image-cleanup filters on scanned pages (see `README.md`). Python 3.10 only, managed with `uv`. Non-commercial (the DocEnTr weights are CC BY-NC 4.0).

## Commands

```bash
uv sync                                  # runtime + dev deps (torch is NOT included)
uv sync --group neural                   # add torch/einops/vit-pytorch for the neural filter from source
uv run python -m palimpsest [path]       # run the app, optionally opening a folder/PDF
uv run pytest                            # whole suite (UI tests run Qt offscreen)
uv run pytest tests/core/test_pipeline.py::test_name   # single test
uv run pytest -m slow                    # real-checkpoint comparison; needs weights + torch
./Palimpsest --selftest                  # frozen build only (handled in packaging/entry.py): neural worker starts and finds the pack
packaging/build_macos.sh                 # PyInstaller build (NEURAL_PACK=<dir> reuses a prepared pack); Windows script is unverified
```

`tests/ui/conftest.py` sets `QT_QPA_PLATFORM=offscreen`; subprocess tests must pass it explicitly. Markers: `perf`, `slow`.

## Architecture

Two layers under `src/palimpsest/`, with a strict dependency direction: `ui` imports `core`, never the reverse. `core` is Qt-free.

**`core/`**
- `session.py` — `Session` is the facade the UI talks to. It owns the pages, per-page recipes, crops, orientations, pairings (recto/verso), the neural-output cache, and a `JobManager`. Its heavy calls are meant for background threads.
- `recipe.py` + `filters.py` + `pipeline.py` — a `Recipe` is an ordered list of steps; `filters.REGISTRY` maps `kind` → `FilterSpec` with a `family` of `algorithmic`, `neural` or `pair`. `pipeline.run` is the single place that interprets all three families. Pixel-size params are in full-resolution pixels and multiplied by `scale`, so downscaled previews match full-size output.
- `preview.py` — cached, downscaled rendering; `export.py` — images/PDF/ZIP export.
- `neural/` — DocEnTr runs in a **subprocess** (`neural/worker.py`) so the parent never imports torch and can kill the process to cancel. In frozen builds torch lives in an external "neural pack" under the user data dir (`core/paths.py`, override with `PALIMPSEST_PACK_DIR`). `PALIMPSEST_TINY_MODEL` swaps in a tiny model for tests. Vendored model code is in `neural/third_party/docentr` (licence in its NOTICE.md).
- `pair/` — recto/verso `align`, `crop`, and `separate` (show-through removal, which needs an aligned verso).
- `project.py` — workspace safety rules (`validate_workspace`) and the `palimpsest.json` file; `weights.py` — checkpoint download/import with a licence acknowledgement.

**`ui/`**
- `main_window.py` hosts a library view and an `editor.py` view; `recipe_panel.py`, `filmstrip.py` (thumbnail bar), `compare.py`/`image_view.py` (side-by-side and divider), plus the dialogs.
- `workers.py` runs `Session` calls off the UI thread. `SESSION_POOL` is deliberately single-threaded (pypdfium2 is not thread-safe); `IO_POOL` is for downloads/imports. `scheduler.py` debounces previews (quick draft, then refined; latest request wins).
- All worker threads are given a 16 MB stack: macOS defaults to 512 KB and OpenBLAS (used by alignment) overflowed it with SIGBUS (`tests/ui/test_worker_stacks.py`). Keep that in mind when creating any new thread or pool.

## Conventions that bite

- **Originals are never modified.** Exports and caches go elsewhere; `project.validate_workspace` rejects a workspace that overlaps the originals' folder, and the export dialog refuses the originals' folder.
- **i18n:** source strings are English wrapped in `tr("...")`; Portuguese (default language) lives in `ui/i18n_pt.py` (`PT` dict, `ERRORS` regex patterns for core error messages, translated via `tr_error`). `tests/ui/test_i18n_catalog.py` fails if any `tr()` literal or data-driven label (`param_specs`) lacks a `PT` entry, so add both together. Core error messages stay English.
- **Help menu / credits:** `help_dialog.py` builds its shortcut table from `MainWindow.shortcuts` (action `id=` in `_build_menus`); a test fails if a menu shortcut is missing from it, so give new shortcut actions an `id` and a Help line. Third-party software is listed in `credits.COMPONENTS` (shown by `licenses_dialog.py`, which also needs a `USES` entry); add new dependencies there. Version lives in `palimpsest/__init__.py`, `pyproject.toml` and `packaging/palimpsest.spec`.
- **Weights download:** `weights.json` (repo root, fetched from `main` on GitHub via `weights.CATALOG_URL`) holds only the download addresses; sha256/size stay in the bundled `core/neural/weights_manifest.json` because checkpoints are unpickled by torch. The last good copy is cached as `catalog.json` in the weights folder. The neural pack (torch & co.) is not in the app: frozen builds download it on demand (`Manager.download_pack`, same dialog button as the weights) from the `pack` block of `weights.json` (url + sha256 per `weights.platform_key()`), built by `.github/workflows/neural-pack.yml`; `Session` refuses a neural run until `pack_status() == "ready"`. Overrides without UI: `PALIMPSEST_WEIGHTS_CATALOG_URL`, `Session(source_base_url=)`.
- **Bundled licences:** `THIRD-PARTY-LICENSES.txt` (full texts, incl. the Qt LGPL) is generated by `packaging/gen_third_party.py` from the installed packages and shipped with `LICENSE`/`NOTICE` by the spec; the build scripts regenerate it. After changing runtime dependencies, add them to `PACKAGES` there and to `credits.COMPONENTS`. The neural pack carries torch's own licences.
- **Update check:** `core/update.py` (Qt-free: version parsing, GitHub `releases/latest` GET, notice rules, 24 h interval; `PALIMPSEST_UPDATE_URL` overrides the address) and `MainWindow.check_for_updates`/`start_auto_update_check`; the automatic check is started only by `app.main()`, never by the constructor, so tests never touch the network. State lives in prefs (`update_auto`, `update_last_check`, `update_skipped`). The release tag must equal `pyproject.toml`'s version for the comparison to make sense.
- **Microsoft Store package:** `packaging/msix_stage.py` (testable anywhere) lays out the MSIX folder (app + `neural_pack/` + `STORE_BUILD` marker + generated logos + `AppxManifest.xml`), `build_msix.ps1` runs `--selftest` and `makeappx`, `.github/workflows/msix.yml` drives it. `paths.bundled_pack_dir()` makes a pack next to the executable win over the downloaded one; `paths.is_store_build()` (the marker) hides the update check. Identity values come from Partner Center; the Store signs the package. Never run on real Windows yet.
- Official DocEnTr checkpoints expect BGR pixels normalised with RGB constants; do not convert colour order in the neural worker.
- Packaging uses PyInstaller (`packaging/palimpsest.spec`, hidden imports via `gen_hidden_imports.py`); `tests/test_packaging.py` guards it.
- Design history and the manual release checklist are in `docs/` (`requirements.md`, `superpowers/specs`, `superpowers/plans`).
