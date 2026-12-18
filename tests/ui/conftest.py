import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import threading
import time
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from palimpsest.core import sources
from palimpsest.core import weights as core_weights
from palimpsest.core.pair.align import AlignInfo
from palimpsest.core.preview import PreviewResult
from palimpsest.core.session import BatchResult, PairResult
from palimpsest.core.recipe import Recipe


class FakeWeights:
    def __init__(self):
        self.ack = False
        self.downloads, self.imports, self.acks = [], [], 0
        self.fail = None
        self.names = [core_weights.FILENAME]
        self.pack = "ready"
        self.pack_downloads = 0

    def acknowledged(self):
        return self.ack

    def acknowledge(self):
        self.ack = True
        self.acks += 1

    def status(self, name):
        return "ready" if name in self.downloads else "missing"

    def download(self, name, progress, cancel):
        if self.fail:
            raise self.fail
        progress(0.5)
        progress(1.0)
        self.downloads.append(name)
        return Path(name)

    def pack_status(self):
        return self.pack

    def download_pack(self, progress, cancel):
        progress(1.0)
        self.pack_downloads += 1
        self.pack = "ready"

    def import_file(self, name, path):
        self.imports.append((name, str(path)))
        return Path(name)


class FakeSession:
    """Just enough of palimpsest.core.session.Session for UI tests."""

    def __init__(self, tmp_path: Path, n: int = 3, open_delay: float = 0.0):
        self.dir = tmp_path / "fake"
        self.dir.mkdir(exist_ok=True)
        self.n, self.open_delay = n, open_delay
        self.pages = []
        self.recipes = {}
        self.opened = []
        self._lock = threading.Lock()
        self.inflight = self.max_inflight = 0
        self.preview_calls, self.neural_calls, self.neural_cb = [], [], None
        self.jobs = FakeSession._Jobs()
        self.weights = FakeWeights()
        self.pairings, self.pair_calls, self.pair_result = {}, [], None
        self.export_calls, self.export_cb = [], None
        self.batch_calls, self.batch_cb, self.replicated = [], None, []
        self.crops = {}
        self.preview_error = None
        self.bad_thumbs = set()
        self.unpaired = []
        self.rotations, self.flips, self.orients = [], [], {}
        self.result_thumbs = {}

    def _png(self, name, size=(160, 120), value=200):
        p = self.dir / name
        Image.fromarray(np.full((size[1], size[0]), value, np.uint8)).save(p)
        return p

    def open(self, path):
        time.sleep(self.open_delay)
        if Path(path).name == "empty":
            raise sources.EmptySet("no images in empty")
        self.opened.append(path)
        pages = [sources.Page(f"id{i}", f"p{i + 1}.png", self._png(f"p{i + 1}.png"), None)
                 for i in range(self.n)]
        self.pages = {p.id: p for p in pages}
        self.order = [p.id for p in pages]
        return pages

    def thumbnail(self, page_id):
        if page_id in self.bad_thumbs:
            raise OSError("cannot decode")
        return self._png(f"thumb_{page_id}.png", (64, 48))

    def recipe_for(self, page_id):
        return self.recipes.setdefault(page_id, Recipe([]))

    # ---- editor support -------------------------------------------------------------
    preview_delay = 0.0

    def set_recipe(self, page_id, recipe):
        self.recipes[page_id] = recipe

    def preview(self, page_id, recipe, max_side):
        with self._lock:
            self.inflight += 1
            self.max_inflight = max(self.max_inflight, self.inflight)
        try:
            time.sleep(self.preview_delay)
            if self.preview_error is not None:
                raise self.preview_error
            value = 255
            for st in recipe.steps:
                if st.enabled and st.kind == "sauvola":
                    value = int(round(st.params.get("k", 0.2) * 100))
            self.preview_calls.append((page_id, recipe.to_json(), max_side))
            pending = any(st.enabled and st.kind == "docentr" for st in recipe.steps)
            return PreviewResult(np.full((90, 120), value, np.uint8), pending, False, 0.5)
        finally:
            with self._lock:
                self.inflight -= 1

    def run_neural(self, page_id, recipe, step_id, on_update=None):
        self.neural_calls.append((page_id, step_id))
        self.neural_cb = on_update
        return "job1"

    class _Jobs:
        def __init__(self):
            self.cancelled = []

        def cancel(self, job_id):
            self.cancelled.append(job_id)

    # ---- pairing / batch / export fakes --------------------------------------------------
    def pair(self, recto_id, verso_id, verso_side, gutter_x=None):
        self.pair_calls.append((recto_id, verso_id, verso_side, gutter_x))
        res = self.pair_result or PairResult(
            verso_id, verso_side, gutter_x if verso_side else None,
            np.zeros((60, 80, 3), np.uint8), np.zeros((60, 80, 3), np.uint8),
            AlignInfo(0.2, 0.7, 0.9, 5.0, False))
        self.pairings[recto_id] = res
        return res

    def set_crop(self, page_id, box):
        if box is None:
            self.crops.pop(page_id, None)
        else:
            self.crops[page_id] = box

    def orientation(self, page_id):
        return self.orients.get(page_id, (0, False))

    def rotate(self, page_id, turns):
        self.rotations.append((page_id, turns))
        t, m = self.orientation(page_id)
        self.orients[page_id] = ((t + turns) % 4, m)
        self.pairings.pop(page_id, None)

    def flip(self, page_id, axis):
        self.flips.append((page_id, axis))
        t, m = self.orientation(page_id)
        self.orients[page_id] = ((-t + (2 if axis == "v" else 0)) % 4, not m)
        self.pairings.pop(page_id, None)

    def unpair(self, page_id):
        self.unpaired.append(page_id)
        self.pairings.pop(page_id, None)

    def auto_crop(self, page_id):
        return (1, 2, 30, 40)

    def replicate(self, recipe, page_ids):
        self.replicated.append((recipe.to_json(), list(page_ids)))
        return {pid: recipe for pid in page_ids}

    def run_batch(self, page_ids, recipe, on_update=None):
        self.batch_calls.append(list(page_ids))
        self.batch_cb = on_update
        return "jobB"

    def export_pages(self, page_ids, workspace, kind, fmt="png", name="export", on_update=None):
        self.export_calls.append((list(page_ids), str(workspace), kind, fmt))
        self.export_cb = on_update
        return "jobE"

    def close(self):
        pass


@pytest.fixture
def fake_session(tmp_path):
    return FakeSession(tmp_path)


@pytest.fixture(autouse=True)
def _isolated_preferences(tmp_path_factory):
    """Every UI test starts in English with empty preferences (never the user's real ones)."""
    from palimpsest.ui import i18n, prefs
    prefs.use_file(tmp_path_factory.mktemp("prefs") / "p.ini")
    i18n.set_language("en")
    yield
    i18n.set_language("en")
