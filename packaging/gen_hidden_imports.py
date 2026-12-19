"""Write the stdlib modules the neural pack imports, one per line.

PyInstaller only bundles stdlib modules the app itself imports, but torch (loaded at run
time from the external neural pack) needs many more (pickletools, unittest.mock, ...).
Run this with a Python that has the pack on its path:

    python packaging/gen_hidden_imports.py --pack build/neural_pack --out build/hidden_imports.txt
"""
import argparse
import importlib
import sys
from pathlib import Path

PACK_MODULES = ("torch", "einops", "vit_pytorch")


def stdlib_modules_loaded(names=PACK_MODULES) -> "list[str]":
    for n in names:
        importlib.import_module(n)
    # full dotted names (unittest.mock, not just unittest); compare by top-level package
    return sorted(m for m in sys.modules
                  if m.split(".")[0] in sys.stdlib_module_names and not m.startswith("_"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", help="folder holding torch, einops, vit_pytorch")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.pack:
        sys.path.insert(0, a.pack)
    mods = stdlib_modules_loaded()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(mods) + "\n", encoding="utf-8")
    print(f"{len(mods)} stdlib modules -> {a.out}")


if __name__ == "__main__":
    main()
