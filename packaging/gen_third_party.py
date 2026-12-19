"""Write THIRD-PARTY-LICENSES.txt: the full licence texts of what the app bundle ships, as BSD/MIT/Apache
and the LGPL require. Reads the texts from the installed packages (run it in the project venv after
`uv sync`), so it follows the versions actually bundled. Commit the output; the PyInstaller spec ships it.

    uv run python packaging/gen_third_party.py
"""
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LICENCE_NAMES = ("LICENSE", "LICENCE", "COPYING", "NOTICE")

# pypdfium2 lists the licences of every platform it builds for; only macOS and Windows are shipped.
OTHER_PLATFORMS = {"android", "cibw_musl", "pbin_musl"}

PACKAGES = ["numpy", "opencv-python", "scikit-image", "scipy", "Pillow", "pypdfium2", "platformdirs"]

QT_NOTICE = """PySide6 (Qt for Python) and Qt 6 are used under the GNU Lesser General Public License v3
(LGPL-3.0). They are bundled as separate dynamic libraries; you may replace them with your own build
of the same version. The licence texts follow: the LGPL-3.0, which incorporates the GPL-3.0.
Source and build information: https://code.qt.io/ and https://doc.qt.io/qtforpython-6/"""


def files_of(name: str) -> "list[tuple[str, str]]":
    d = distribution(name)
    out = []
    for f in sorted(d.files or [], key=str):
        parts = f.parts
        in_info = parts[0].endswith(".dist-info")
        if not in_info:
            continue
        if not (f.name.upper().split(".")[0] in LICENCE_NAMES or "licenses" in parts or "LICENSES" in parts):
            continue
        if OTHER_PLATFORMS & set(parts):
            continue
        p = Path(d.locate_file(f))
        if p.is_file():
            out.append((f"{name}  ({'/'.join(parts[1:])})", p.read_text(encoding="utf-8", errors="replace")))
    return out


def main() -> None:
    bar = "=" * 78
    chunks = ["Third-party licences shipped with Palimpsest\n\nPalimpsest's own code is Apache-2.0 (see LICENSE and NOTICE). "
              "The DocEnTr model code and weights are CC BY-NC 4.0 (see NOTICE).\n"]
    for pkg in PACKAGES:
        d = distribution(pkg)
        chunks.append(f"{bar}\n{d.metadata['Name']} {d.version}\n{bar}\n")
        seen = set()
        for title, text in files_of(pkg):
            if text in seen:
                continue
            seen.add(text)
            chunks.append(f"--- {title}\n\n{text.strip()}\n")
    chunks.append(f"{bar}\nPySide6 / Qt\n{bar}\n\n{QT_NOTICE}\n")
    for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        text = (ROOT / "packaging" / "licenses" / name).read_text(encoding="utf-8").strip()
        chunks.append(f"--- {name}\n\n{text}\n")
    (ROOT / "THIRD-PARTY-LICENSES.txt").write_text("\n".join(chunks), encoding="utf-8")
    print("wrote THIRD-PARTY-LICENSES.txt")


if __name__ == "__main__":
    main()
