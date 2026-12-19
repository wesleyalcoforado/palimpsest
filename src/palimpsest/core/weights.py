"""Model weights: acknowledge licence, download (verified), or import a file."""
import hashlib
import json
import os
import platform
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from importlib import resources
from pathlib import Path
from typing import Callable


class AckRequired(Exception):
    pass


class ChecksumMismatch(Exception):
    pass


class Cancelled(Exception):
    pass


class CatalogUnavailable(Exception):
    """The download list could not be fetched and there is no earlier copy of it."""


class NotPublished(Exception):
    """The download list does not (yet) give an address for this file."""


# The list of where each checkpoint can be downloaded lives in the repository, so the addresses can
# change without a new release. It carries only addresses: the sha256 of each file is pinned in the
# bundled manifest, because the checkpoints are unpickled by torch.
CATALOG_URL = "https://raw.githubusercontent.com/wesleyalcoforado/palimpsest/main/weights.json"
CATALOG_SCHEMA = 1


def platform_key() -> str:
    """Which neural pack this machine needs: macos-arm64, macos-x64, windows-x64 (linux: none)."""
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    if sys.platform == "darwin":
        return f"macos-{arch}"
    if sys.platform == "win32":
        return f"windows-{arch}"
    return f"linux-{arch}"


def checkpoint_filename(year: str) -> str:
    return f"best-model_8_{year}base_256_8.pt"


# The one model the app offers (DocEnTr trained on H-DIBCO 2018). Users never choose a variant.
YEAR = "2018"
FILENAME = checkpoint_filename(YEAR)


class Manager:
    def __init__(self, dir: Path, source_base_url: str = "", manifest: "dict | None" = None,
                 catalog_url: "str | None" = None, pack_dir: "Path | None" = None):
        self.dir = Path(dir)
        self.source_base_url = source_base_url          # optional mirror; the catalog is used when empty
        self.catalog_url = catalog_url or os.environ.get("PALIMPSEST_WEIGHTS_CATALOG_URL") or CATALOG_URL
        self._catalog: "dict[str, str] | None" = None
        self._pack: "dict[str, dict]" = {}
        self.pack_dir = Path(pack_dir) if pack_dir else None      # only frozen builds need a downloaded pack
        self.manifest = manifest if manifest is not None else self.default_manifest()

    @staticmethod
    def default_manifest() -> dict:
        text = resources.files("palimpsest.core.neural").joinpath("weights_manifest.json").read_text(encoding="utf-8")
        return json.loads(text)

    # --- licence acknowledgement -------------------------------------------------
    @property
    def _ack_file(self) -> Path:
        return self.dir / "ACKNOWLEDGED.json"

    def acknowledged(self) -> bool:
        return self._ack_file.exists()

    def acknowledge(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self._ack_file.write_text(json.dumps({"licence": "CC BY-NC 4.0", "at": time.time()}), encoding="utf-8")

    # --- files ------------------------------------------------------------------
    def path(self, name: str) -> Path:
        return self.dir / name

    def status(self, name: str) -> str:
        return "ready" if self.path(name).is_file() else "missing"

    def _expected(self, name: str) -> str:
        return self.manifest[name]["sha256"]

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    # --- where to download from -------------------------------------------------
    @property
    def _catalog_cache(self) -> Path:
        return self.dir / "catalog.json"

    def _parse_catalog(self, text: str) -> "dict[str, str]":
        """name -> https address, for the files this app knows; anything else is ignored.
        The neural packs listed under "pack" are kept in self._pack_parsed."""
        data = json.loads(text)
        if not isinstance(data, dict) or data.get("schema") != CATALOG_SCHEMA:
            raise ValueError("unsupported download list")
        out = {}
        for name, entry in (data.get("files") or {}).items():
            url = entry.get("url", "") if isinstance(entry, dict) else ""
            if name in self.manifest and isinstance(url, str) and url.startswith("https://"):
                out[name] = url
        packs = {}
        for key, entry in (data.get("pack") or {}).items():
            if (isinstance(entry, dict) and str(entry.get("url", "")).startswith("https://")
                    and len(str(entry.get("sha256", ""))) == 64):
                packs[key] = {"url": entry["url"], "sha256": entry["sha256"].lower(),
                              "size": int(entry.get("size") or 0)}
        self._pack_parsed = packs
        return out

    def fetch_catalog(self, timeout: float = 15) -> "dict[str, str]":
        """Download the list of addresses (and keep the last good copy for offline use)."""
        try:
            with urllib.request.urlopen(self.catalog_url, timeout=timeout) as resp:
                text = resp.read().decode("utf-8")
            catalog = self._parse_catalog(text)
            self.dir.mkdir(parents=True, exist_ok=True)
            self._catalog_cache.write_text(text, encoding="utf-8")
        except Exception as e:
            try:
                catalog = self._parse_catalog(self._catalog_cache.read_text(encoding="utf-8"))
            except Exception:
                raise CatalogUnavailable(
                    "cannot fetch the download list; check your connection or import the file") from e
        self._catalog = catalog
        self._pack = getattr(self, "_pack_parsed", {})
        return catalog

    def url_for(self, name: str) -> str:
        if self.source_base_url:
            return self.source_base_url.rstrip("/") + "/" + name
        catalog = self._catalog if self._catalog is not None else self.fetch_catalog()
        if name not in catalog:
            raise NotPublished(f"{name} is not available for download yet; import the file instead")
        return catalog[name]

    def download(self, name: str, progress: Callable[[float], None],
                 cancel: threading.Event) -> Path:
        if not self.acknowledged():
            raise AckRequired("licence must be acknowledged before downloading weights")
        expected = self._expected(name)
        url = self.url_for(name)
        self.dir.mkdir(parents=True, exist_ok=True)
        part = self.dir / (name + ".part")
        try:
            with urllib.request.urlopen(url, timeout=30) as resp, open(part, "wb") as out:
                total = int(resp.headers.get("Content-Length") or self.manifest[name].get("size", 0))
                done = 0
                while True:
                    chunk = resp.read(1 << 18)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    progress(min(1.0, done / total) if total else 0.0)
                    if cancel.is_set():
                        raise Cancelled()
            if self._sha256(part) != expected:
                raise ChecksumMismatch(f"{name}: sha256 does not match")
            part.replace(self.path(name))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return self.path(name)

    def import_file(self, name: str, source: Path) -> Path:
        expected = self._expected(name)
        if self._sha256(Path(source)) != expected:
            raise ChecksumMismatch(f"{source} is not the expected {name}")
        self.dir.mkdir(parents=True, exist_ok=True)
        part = self.dir / (name + ".part")
        try:
            shutil.copyfile(source, part)
            part.replace(self.path(name))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return self.path(name)

    # --- the neural pack (torch & co.), downloaded on demand for frozen builds ------------
    def pack_status(self) -> str:
        if self.pack_dir is None:
            return "ready"                                   # running from source: torch is in the environment
        return "ready" if (self.pack_dir / "torch" / "__init__.py").is_file() else "missing"

    def download_pack(self, progress: Callable[[float], None], cancel: threading.Event) -> Path:
        """Download the pack for this system, check its sha256 (from the catalog, which lives in the
        project's repository like the app's own releases), and unpack it atomically into pack_dir."""
        if self.pack_dir is None:
            raise NotPublished("this build does not use a neural pack")
        if not self.acknowledged():
            raise AckRequired("licence must be acknowledged before downloading weights")
        if self._catalog is None:
            self.fetch_catalog()
        entry = self._pack.get(platform_key())
        if entry is None:
            raise NotPublished("the neural pack for this system is not available for download yet")
        self.dir.mkdir(parents=True, exist_ok=True)
        part = self.dir / "neural_pack.zip.part"
        try:
            with urllib.request.urlopen(entry["url"], timeout=30) as resp, open(part, "wb") as out:
                total = int(resp.headers.get("Content-Length") or entry["size"] or 0)
                done = 0
                while True:
                    chunk = resp.read(1 << 18)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    progress(0.9 * min(1.0, done / total) if total else 0.0)
                    if cancel.is_set():
                        raise Cancelled()
            if self._sha256(part) != entry["sha256"]:
                raise ChecksumMismatch("neural pack: sha256 does not match")
            _unpack(part, self.pack_dir, cancel)
            progress(1.0)
        finally:
            part.unlink(missing_ok=True)
        return self.pack_dir


def _unpack(archive: Path, dest: Path, cancel: threading.Event) -> None:
    """Extract into a sibling folder, then swap it in: an interrupted unpack never leaves a half pack.
    Refuses paths that escape the folder; keeps symlinks and the executable bit (zipfile drops both)."""
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if cancel.is_set():
                    raise Cancelled()
                if info.filename.startswith("__MACOSX/"):
                    continue
                target = (tmp / info.filename).resolve()
                if not target.is_relative_to(tmp.resolve()):
                    raise ChecksumMismatch("neural pack: unsafe path in the archive")
                mode = info.external_attr >> 16
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                if (mode & 0o170000) == 0o120000:            # symlink: the entry's data is its target
                    link = z.read(info).decode()
                    if not (target.parent / link).resolve().is_relative_to(tmp.resolve()):
                        raise ChecksumMismatch("neural pack: unsafe link in the archive")
                    target.symlink_to(link)
                    continue
                with z.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)
                if mode & 0o111:
                    target.chmod(target.stat().st_mode | 0o111)
        top = [p for p in tmp.iterdir()]
        root = top[0] if len(top) == 1 and top[0].is_dir() else tmp     # the zip wraps everything in one folder
        shutil.rmtree(dest, ignore_errors=True)
        root.replace(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
