"""Lays out the folder that makeappx turns into the Microsoft Store package (MSIX).

    python packaging/msix_stage.py --app dist/Palimpsest --pack build/neural_pack --out build/msix \
        --identity <Package/Identity/Name> --publisher "CN=..." --publisher-display "<name>"

Identity, publisher and publisher display name must be the ones Partner Center shows for the reserved app
name (Product management > Product identity); the Store rejects a package that does not match them.
The Store signs the package itself, so nothing here needs a certificate.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path
from xml.sax.saxutils import quoteattr

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "src" / "palimpsest" / "ui" / "assets" / "app_icon.png"

# file name -> (width, height) of the logos the manifest points at
ASSETS = {
    "StoreLogo.png": (50, 50),
    "Square44x44Logo.png": (44, 44),
    "Square71x71Logo.png": (71, 71),
    "Square150x150Logo.png": (150, 150),
    "Square310x310Logo.png": (310, 310),
    "Wide310x150Logo.png": (310, 150),
}

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="uap rescap">
  <Identity Name={identity} Publisher={publisher} Version={version} ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>Palimpsest</DisplayName>
    <PublisherDisplayName>{publisher_display}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.22621.0" />
  </Dependencies>
  <Resources>
    <Resource Language="en-US" />
    <Resource Language="pt-BR" />
  </Resources>
  <Applications>
    <Application Id="Palimpsest" Executable="Palimpsest.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="Palimpsest"
                          Description="Compare image-cleanup filters on scanned pages."
                          BackgroundColor="transparent"
                          Square150x150Logo="Assets\\Square150x150Logo.png"
                          Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png"
                         Square71x71Logo="Assets\\Square71x71Logo.png"
                         Square310x310Logo="Assets\\Square310x310Logo.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
"""


def store_version(version: str) -> str:
    """The Store wants a.b.c.0: the last part is reserved for the Store."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\.0)?", version)
    if not m:
        raise ValueError(f"version {version!r} must look like 1.2.3")
    return ".".join(m.groups()) + ".0"


def write_assets(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    src = Image.open(ICON).convert("RGBA")
    for name, (w, h) in ASSETS.items():
        side = min(w, h)
        logo = src.resize((side, side), Image.LANCZOS)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.paste(logo, ((w - side) // 2, (h - side) // 2), logo)
        canvas.save(dest / name)


def stage(app: Path, pack: Path, out: Path, *, identity: str, publisher: str, publisher_display: str,
          version: str) -> Path:
    if not (app / "Palimpsest.exe").is_file():
        raise FileNotFoundError(f"{app}\\Palimpsest.exe not found: build the app first")
    if not (pack / "torch" / "__init__.py").is_file():
        raise FileNotFoundError(f"{pack} is not a neural pack (no torch/__init__.py)")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(app, out)
    shutil.copytree(pack, out / "neural_pack", symlinks=True)
    (out / "STORE_BUILD").write_text("Microsoft Store package: the Store updates it.\n", encoding="utf-8")
    write_assets(out / "Assets")
    (out / "AppxManifest.xml").write_text(
        MANIFEST.format(identity=quoteattr(identity), publisher=quoteattr(publisher),
                        publisher_display=publisher_display.replace("&", "&amp;").replace("<", "&lt;"),
                        version=quoteattr(store_version(version))),
        encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--pack", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--identity", required=True)
    ap.add_argument("--publisher", required=True)
    ap.add_argument("--publisher-display", required=True)
    ap.add_argument("--version", required=True)
    a = ap.parse_args(argv)
    stage(a.app, a.pack, a.out, identity=a.identity, publisher=a.publisher,
          publisher_display=a.publisher_display, version=a.version)
    print(f"staged {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
