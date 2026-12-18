"""Per-user locations. Caches never live beside the originals."""
import os
from pathlib import Path

from platformdirs import user_cache_dir, user_data_dir


def cache_dir() -> Path:
    d = Path(user_cache_dir("Palimpsest", appauthor=False))
    d.mkdir(parents=True, exist_ok=True)
    return d


def neural_pack_dir() -> Path:
    """Where the downloaded neural pack (torch and friends) lives for frozen builds."""
    override = os.environ.get("PALIMPSEST_PACK_DIR")        # for tests and portable installs
    return Path(override) if override else Path(user_data_dir("Palimpsest", appauthor=False)) / "neural_pack"
