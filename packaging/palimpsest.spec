# PyInstaller spec (one-folder). Build with:  pyinstaller packaging/palimpsest.spec --noconfirm
# torch is deliberately excluded: it ships as a separate "neural pack" (see docs/requirements.md).
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent
hidden_file = Path(os.environ.get("PALIMPSEST_HIDDEN_IMPORTS", ROOT / "build" / "hidden_imports.txt"))
hidden = [l.strip() for l in hidden_file.read_text().splitlines() if l.strip()] if hidden_file.exists() else []
if not hidden:
    print("WARNING: no hidden_imports.txt; the frozen app will not be able to load the neural pack")

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    datas=collect_data_files("palimpsest") + [   # weights_manifest.json, vendored NOTICE, then the licence texts
        (str(ROOT / f), ".") for f in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt")],
    hiddenimports=hidden + ["palimpsest.core.neural.worker",
                            "palimpsest.core.neural.third_party.docentr.binae"],
    excludes=["torch", "torchvision", "einops", "vit_pytorch", "tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Palimpsest", console=False,
          icon=str(ROOT / "packaging" / ("palimpsest.ico" if sys.platform == "win32" else "palimpsest.icns")))
coll = COLLECT(exe, a.binaries, a.datas, name="Palimpsest")
app = BUNDLE(coll, name="Palimpsest.app", icon=str(ROOT / "packaging" / "palimpsest.icns"), bundle_identifier="app.palimpsest.desktop",
             info_plist={"NSHighResolutionCapable": True, "CFBundleShortVersionString": "0.1.0"})
