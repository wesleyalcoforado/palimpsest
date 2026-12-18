"""Recently opened items (last 5) and the place the Open dialogs start in."""
import json
from pathlib import Path

from . import prefs

MAX = 5


def _load() -> "list[str]":
    try:
        items = json.loads(prefs.get("recent", "[]"))
    except ValueError:
        return []
    return [i for i in items if isinstance(i, str)] if isinstance(items, list) else []


def add(path) -> None:
    p = str(Path(path).resolve())
    items = [p] + [i for i in _load() if i != p]
    prefs.set("recent", json.dumps(items[:MAX]))


def existing() -> "list[Path]":
    """Recent items that are still on disk, newest first."""
    return [Path(i) for i in _load() if Path(i).exists()]


def start_dir() -> str:
    """Folder for the Open dialogs: the last opened folder, or the folder of the last opened file.
    Empty (the dialog's own default) when there is none or it is gone."""
    items = _load()
    if not items:
        return ""
    p = Path(items[0])
    d = p if p.is_dir() else p.parent
    return str(d) if d.is_dir() else ""
