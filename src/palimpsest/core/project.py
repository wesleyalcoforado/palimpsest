"""Workspace rules and the small project file that remembers recipes and pairings."""
import json
import unicodedata
from pathlib import Path

FILE_NAME = "palimpsest.json"


class UnsafeWorkspace(Exception):
    pass


def _same_place_key(p: Path) -> Path:
    """Spelling-proof form of a path: Unicode-normalised and case-folded, so `SCANS` vs
    `scans` and NFC vs NFD names of one folder compare equal. Over-cautious on
    case-sensitive filesystems, which only ever refuses a safe workspace."""
    return Path(unicodedata.normalize("NFC", str(p)).casefold())


def validate_workspace(workspace: Path, originals: "list[Path]") -> Path:
    """The workspace must be separate from where the originals live (never equal,
    never containing them, never inside their folder). Returns the resolved path."""
    ws = Path(workspace).resolve()
    for o in originals:
        o = Path(o).resolve()
        folder = o if o.is_dir() else o.parent
        a, b = _same_place_key(ws), _same_place_key(folder)
        if a == b or a.is_relative_to(b) or b.is_relative_to(a):
            raise UnsafeWorkspace(
                f"workspace {ws} overlaps the folder of the originals ({folder}); choose another folder")
    return ws


def save(workspace: Path, state: dict) -> Path:
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    final = workspace / FILE_NAME
    part = workspace / (FILE_NAME + ".part")
    try:
        part.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)
    return final


def load(workspace: Path) -> "dict | None":
    f = Path(workspace) / FILE_NAME
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
