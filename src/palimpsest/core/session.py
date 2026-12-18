"""The facade the UI talks to. Qt-free; heavy calls are meant for background threads."""
import hashlib
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from platformdirs import user_data_dir

import shutil
import uuid

from . import export, neural, paths, pipeline, preview, project, sources, weights
from .jobs import JobManager
from .pair import align as pair_align
from .pair import crop as pair_crop
from .recipe import Recipe
from .sources import Page

WORKING_LONG_SIDE = pipeline.WORKING_LONG_SIDE


class MissingWeights(Exception):
    pass


class ExportError(Exception):
    pass


@dataclass
class PairResult:
    verso_id: str
    verso_side: "str | None"
    gutter_x: "int | None"
    verso_aligned: np.ndarray          # in the recto's frame, at working resolution
    overlay: np.ndarray
    info: object                       # pair_align.AlignInfo


@dataclass
class BatchResult:
    done: "list[str]"
    skipped_unpaired: "list[str]"


def _checkpoint_path(session: "Session", year: str) -> Path:
    p = session.weights.path(weights.checkpoint_filename(year))
    if not p.is_file():
        raise MissingWeights(f"weights for {year} are not downloaded; download or import them first")
    return p


def _neural_step(recipe: Recipe):
    from .filters import REGISTRY
    for s in recipe.steps:
        spec = REGISTRY.get(s.kind)
        if s.enabled and spec is not None and spec.family == "neural":
            return s
    return None


def _has_enabled_pair_step(recipe: Recipe) -> bool:
    from .filters import REGISTRY
    return any(s.enabled and s.kind in REGISTRY and REGISTRY[s.kind].family == "pair"
               for s in recipe.steps)


def _pair_before(recipe: Recipe, neural_step) -> bool:
    """True when an enabled show-through step runs before the neural step (its input then
    depends on the pairing)."""
    from .filters import REGISTRY
    for s in recipe.steps:
        if s is neural_step or s.id == neural_step.id:
            return False
        if s.enabled and s.kind in REGISTRY and REGISTRY[s.kind].family == "pair":
            return True
    return False


def _to_bgr(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else img


RAW_IN_MEMORY = 3                      # neural outputs kept in RAM (~56 MB each at 4320x3240)
RAW_DISK_BUDGET = 2 * 1024 ** 3        # older ones on disk are removed at start-up


def _prune_neural_cache() -> None:
    root = paths.cache_dir()
    tmp = root / "neural_tmp"
    if tmp.is_dir():
        for f in tmp.iterdir():
            f.unlink(missing_ok=True)                  # leftovers of a killed run
    d = root / "neural_raw"
    if d.is_dir():
        files = sorted(((f.stat().st_mtime, f) for f in d.glob("*.npy")), reverse=True)
        used = 0
        for _, f in files:                              # newest first, keep while within budget
            used += f.stat().st_size
            if used > RAW_DISK_BUDGET:
                f.unlink(missing_ok=True)
        for f in d.glob("*.part.npy"):
            f.unlink(missing_ok=True)


class Session:
    def __init__(self, weights_dir: "Path | None" = None, source_base_url: str = "",
                 pack_dir: "Path | None" = None):
        wdir = Path(weights_dir) if weights_dir else Path(user_data_dir("Palimpsest", appauthor=False)) / "weights"
        self.weights = weights.Manager(wdir, source_base_url, pack_dir=pack_dir)
        self.pack_dir = Path(pack_dir) if pack_dir else None   # external torch, frozen builds only
        _prune_neural_cache()
        self.jobs = JobManager()
        self.pages: "dict[str, Page]" = {}
        self.order: "list[str]" = []
        self.crops: "dict[str, tuple]" = {}
        self.orients: "dict[str, tuple]" = {}
        self.recipes: "dict[str, Recipe]" = {}
        self.pairings: "dict[str, PairResult]" = {}
        self._raw: "dict[str, np.ndarray]" = {}
        self.result_thumbs: "dict[str, np.ndarray]" = {}     # small renders of each page's result, for the strips

    def close(self) -> None:
        self.jobs.close()

    # ---- pages ---------------------------------------------------------------
    def open(self, path: Path) -> "list[Page]":
        pages = sources.open_set(Path(path))
        self.pages = {p.id: p for p in pages}
        self.order = [p.id for p in pages]
        self.crops.clear(); self.orients.clear(); self.recipes.clear(); self.pairings.clear(); self._raw.clear(); self.result_thumbs.clear()
        preview.clear_cache()
        return pages

    def _oriented(self, page_id: str) -> Page:
        return sources.with_orient(self.pages[page_id], self.orientation(page_id))

    def effective(self, page_id: str) -> Page:
        return sources.with_crop(self._oriented(page_id), self.crops.get(page_id))

    # ---- orientation (turn / mirror) ---------------------------------------------
    def orientation(self, page_id: str) -> tuple:
        return self.orients.get(page_id, (0, False))

    def _set_orientation(self, page_id: str, orient: tuple) -> None:
        orient = (int(orient[0]) % 4, bool(orient[1]))
        if orient == (0, False):
            self.orients.pop(page_id, None)
        else:
            self.orients[page_id] = orient
        self.result_thumbs.pop(page_id, None)
        # crops and alignments were made in the old frame
        self.crops.pop(page_id, None)
        self.pairings.pop(page_id, None)
        for rid in [r for r, p in self.pairings.items() if p.verso_id == page_id]:
            del self.pairings[rid]

    def rotate(self, page_id: str, quarter_turns: int) -> None:
        turns, mirrored = self.orientation(page_id)
        self._set_orientation(page_id, (turns + quarter_turns, mirrored))

    def flip(self, page_id: str, axis: str) -> None:
        """Mirror what the user sees: 'h' left-right, 'v' top-bottom."""
        turns, mirrored = self.orientation(page_id)
        if axis == "h":
            self._set_orientation(page_id, (-turns, not mirrored))
        elif axis == "v":
            self._set_orientation(page_id, (-turns + 2, not mirrored))
        else:
            raise ValueError(axis)

    def thumbnail(self, page_id: str) -> Path:
        return sources.thumbnail(self.effective(page_id))

    def set_crop(self, page_id: str, box: "tuple | None") -> None:
        self.pairings.pop(page_id, None)       # an alignment is only valid in the frame it was made in
        if box is None:
            self.crops.pop(page_id, None)
        else:
            self.crops[page_id] = tuple(int(v) for v in box)

    def auto_crop(self, page_id: str) -> tuple:
        return pair_crop.sheet_box(sources.load_page(self._oriented(page_id)))

    # ---- recipes -------------------------------------------------------------
    def recipe_for(self, page_id: str) -> Recipe:
        return self.recipes.setdefault(page_id, Recipe([]))

    def set_recipe(self, page_id: str, recipe: Recipe) -> None:
        self.recipes[page_id] = Recipe.from_json(recipe.to_json())

    def replicate(self, recipe: Recipe, page_ids: "list[str]") -> "dict[str, Recipe]":
        """Copy the filter steps and parameters; never pairings or crops."""
        out = {}
        for pid in page_ids:
            out[pid] = Recipe.from_json(recipe.to_json())
            self.recipes[pid] = out[pid]
        return out

    # ---- neural raw cache -----------------------------------------------------
    def _raw_key(self, page_id: str, recipe: Recipe, step) -> str:
        eff = self.effective(page_id)
        extra = ""
        pair = self.pairings.get(page_id)
        if pair is not None and _pair_before(recipe, step):
            v = np.ascontiguousarray(pair.verso_aligned)
            extra = f"pair:{v.shape}:{hashlib.sha1(v.tobytes()).hexdigest()[:16]}"
        return neural.cache_key(eff.id, recipe, step.id, weights.YEAR, extra)

    def _raw_get(self, key: str):
        if key in self._raw:
            self._raw[key] = self._raw.pop(key)       # most recently used goes last
            return self._raw[key]
        f = paths.cache_dir() / "neural_raw" / f"{key}.npy"
        if f.is_file():
            self._remember(key, np.load(f))
            return self._raw[key]
        return None

    def _remember(self, key: str, raw: np.ndarray) -> None:
        self._raw.pop(key, None)
        self._raw[key] = raw
        while len(self._raw) > RAW_IN_MEMORY:
            self._raw.pop(next(iter(self._raw)))

    def _raw_put(self, key: str, raw: np.ndarray) -> None:
        self._remember(key, raw)
        d = paths.cache_dir() / "neural_raw"
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f"{key}.part.npy"
        np.save(tmp, raw)
        tmp.replace(d / f"{key}.npy")

    def neural_raw_for(self, page_id: str, recipe: Recipe):
        step = _neural_step(recipe)
        return None if step is None else self._raw_get(self._raw_key(page_id, recipe, step))

    # ---- preview ---------------------------------------------------------------
    def preview(self, page_id: str, recipe: Recipe, max_side: int):
        pair = self.pairings.get(page_id)
        return preview.render(self.effective(page_id), recipe, max_side,
                              neural_raw=self.neural_raw_for(page_id, recipe),
                              verso_aligned=None if pair is None else pair.verso_aligned)

    # ---- neural jobs -----------------------------------------------------------
    def _ensure_neural(self, page_id, recipe, step, progress, cancel) -> str:
        key = self._raw_key(page_id, recipe, step)
        if self._raw_get(key) is not None:
            progress(1.0)
            return key
        ckpt = _checkpoint_path(self, weights.YEAR)
        if self.weights.pack_status() != "ready":
            raise MissingWeights("the neural pack is not downloaded; open the neural weights dialog to download it")
        pair = self.pairings.get(page_id)
        full = sources.load_page(self.effective(page_id))
        prior = pipeline.run(full, recipe, 1.0, stop_before=step.id,
                             verso_aligned=None if pair is None else pair.verso_aligned)
        extra = {} if self.pack_dir is None else {"pack_dir": self.pack_dir}
        raw = neural.run_raw(_to_bgr(prior.image), ckpt, neural.pick_device(), progress, cancel, **extra)
        self._raw_put(key, raw)
        return key

    def run_neural(self, page_id: str, recipe: Recipe, step_id: str, on_update=None) -> str:
        recipe = Recipe.from_json(recipe.to_json())          # snapshot: the UI may keep editing
        step = next(s for s in recipe.steps if s.id == step_id)
        return self.jobs.submit(
            lambda progress, cancel: self._ensure_neural(page_id, recipe, step, progress, cancel),
            on_update)

    # ---- pairing -----------------------------------------------------------------
    def pair(self, recto_id: str, verso_id: str, verso_side: "str | None",
             gutter_x: "int | None" = None) -> PairResult:
        recto = sources.load_page(self.effective(recto_id))
        if verso_side in ("left", "right"):
            verso, gutter_x = pair_crop.spread_half(
                sources.load_page(self._oriented(verso_id)), verso_side, gutter_x)
        else:
            verso, gutter_x = sources.load_page(self.effective(verso_id)), None
        s = min(1.0, WORKING_LONG_SIDE / max(recto.shape[:2]))
        if s < 1.0:
            recto = cv2.resize(recto, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        aligned, info = pair_align.align(recto, verso)
        res = PairResult(verso_id, verso_side, gutter_x, aligned,
                         pair_align.overlay(recto, aligned), info)
        self.pairings[recto_id] = res
        return res

    # ---- batch -------------------------------------------------------------------
    def unpair(self, page_id: str) -> None:
        self.pairings.pop(page_id, None)

    def run_batch(self, page_ids: "list[str]", recipe: Recipe, on_update=None) -> str:
        recipe = Recipe.from_json(recipe.to_json())

        def job(progress, cancel: threading.Event) -> BatchResult:
            step = _neural_step(recipe)
            done, skipped = [], []
            n = max(1, len(page_ids))
            for i, pid in enumerate(page_ids):
                if cancel.is_set():
                    raise weights.Cancelled()
                if _has_enabled_pair_step(recipe) and pid not in self.pairings:
                    skipped.append(pid)
                if step is not None:
                    self._ensure_neural(pid, recipe, step,
                                        lambda f, i=i: progress((i + f) / n), cancel)
                done.append(pid)
                progress((i + 1) / n)
            return BatchResult(done, skipped)

        return self.jobs.submit(job, on_update)

    # ---- export ------------------------------------------------------------------
    def export_pages(self, page_ids: "list[str]", workspace: Path, kind: str,
                     fmt: str = "png", name: str = "export", on_update=None) -> str:
        """kind: 'images' (files in <workspace>/images), 'pdf' or 'zip' (one file)."""
        if kind not in ("images", "pdf", "zip"):
            raise ValueError(kind)
        recipes = {pid: Recipe.from_json(self.recipe_for(pid).to_json()) for pid in page_ids}

        def job(progress, cancel: threading.Event):
            ws = project.validate_workspace(
                Path(workspace), [self.pages[pid].source for pid in page_ids])
            # 1. Check every page first, so a missing neural result fails before any file exists.
            raws, skipped = {}, []
            for pid in page_ids:
                recipe = recipes[pid]
                step = _neural_step(recipe)
                if step is not None:
                    raw = self._raw_get(self._raw_key(pid, recipe, step))
                    if raw is None:
                        raise ExportError(
                            f"{self.pages[pid].label}: apply the neural filter before exporting")
                    raws[pid] = raw
                if _has_enabled_pair_step(recipe) and self.pairings.get(pid) is None:
                    skipped.append(pid)
            # 2. Render into a scratch folder; nothing reaches the destination until all is done.
            ws.mkdir(parents=True, exist_ok=True)
            tmp = ws / f".render-{uuid.uuid4().hex[:8]}"
            rendered = []
            try:
                for i, pid in enumerate(page_ids):
                    if cancel.is_set():
                        raise weights.Cancelled()
                    pair = self.pairings.get(pid)
                    arr = export.render_full(self.effective(pid), recipes[pid], raws.get(pid),
                                             None if pair is None else pair.verso_aligned)
                    rendered.append(export.image(arr, tmp, Path(self.pages[pid].label).stem,
                                                 fmt if kind == "images" else "png"))
                    del arr
                    progress((i + 1) / len(page_ids))
                if cancel.is_set():
                    raise weights.Cancelled()
                if kind == "pdf":
                    outputs = [export.pdf(rendered, ws / f"{name}.pdf")]
                elif kind == "zip":
                    outputs = [export.zip(rendered, ws / f"{name}.zip")]
                else:
                    outputs = [export.publish(p, ws / "images") for p in rendered]
                return {"outputs": outputs, "skipped_unpaired": skipped}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        return self.jobs.submit(job, on_update)
