"""Per-user locations. Caches never live beside the originals."""
import os
import sys
from pathlib import Path

from platformdirs import user_cache_dir, user_data_dir


def cache_dir() -> Path:
    d = Path(user_cache_dir("Palimpsest", appauthor=False))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _app_dir() -> "Path | None":
    """Folder of the frozen executable (None when running from source)."""
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else None


def bundled_pack_dir() -> "Path | None":
    """A neural pack shipped inside the app (the Microsoft Store package), if there is one."""
    app = _app_dir()
    pack = app / "neural_pack" if app else None
    return pack if pack and (pack / "torch" / "__init__.py").is_file() else None


def is_store_build() -> bool:
    """True for the Microsoft Store package: the Store updates it, so the app never checks for updates.
    packaging/build_msix.ps1 drops this marker file next to the executable."""
    app = _app_dir()
    return bool(app and (app / "STORE_BUILD").is_file())


def neural_pack_dir() -> Path:
    """Where the neural pack (torch and friends) lives for frozen builds: the environment override
    (tests, portable installs), else a pack bundled with the app, else the downloaded one."""
    override = os.environ.get("PALIMPSEST_PACK_DIR")
    if override:
        return Path(override)
    return bundled_pack_dir() or Path(user_data_dir("Palimpsest", appauthor=False)) / "neural_pack"
