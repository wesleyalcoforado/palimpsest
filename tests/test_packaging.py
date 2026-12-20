import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging" / "gen_hidden_imports.py"


def _load():
    spec = importlib.util.spec_from_file_location("gen_hidden_imports", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_hidden_imports_use_full_dotted_stdlib_names_only():
    mods = _load().stdlib_modules_loaded(names=("unittest.mock", "json"))
    assert "unittest.mock" in mods and "json.decoder" in mods
    assert "numpy" not in mods and not any(m.startswith("_") for m in mods)


def test_third_party_licences_cover_every_runtime_dependency():
    """The file shipped in the bundle must name every runtime dependency (BSD/MIT/Apache/LGPL require the texts)."""
    import re
    from importlib.metadata import requires
    root = Path(__file__).parents[1]
    deps = [r for r in requires("palimpsest") if "extra ==" not in r]
    names = {re.split(r"[<>=!~\[ ]", d, maxsplit=1)[0].lower() for d in deps}
    text = (root / "THIRD-PARTY-LICENSES.txt").read_text(encoding="utf-8").lower()
    missing = [n for n in names if n not in {"pyside6-essentials"} and n not in text]
    assert not missing, missing
    assert "gnu lesser general public license" in text           # Qt
    spec = (root / "packaging" / "palimpsest.spec").read_text(encoding="utf-8")
    assert all(f in spec for f in ("LICENSE", "NOTICE", "THIRD-PARTY-LICENSES.txt"))


def _fake_app(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / "Palimpsest.exe").write_bytes(b"MZ")
    pack = tmp_path / "pack"
    (pack / "torch").mkdir(parents=True)
    (pack / "torch" / "__init__.py").write_text("")
    return app, pack


def test_msix_stage_lays_out_a_store_package(tmp_path):
    import importlib.util
    import xml.etree.ElementTree as ET
    spec = importlib.util.spec_from_file_location("msix_stage", ROOT / "packaging" / "msix_stage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    app, pack = _fake_app(tmp_path)
    out = mod.stage(app, pack, tmp_path / "out", identity="Me.Palimpsest", publisher="CN=Me & Co",
                    publisher_display="Me & Co", version="0.1.0")
    assert (out / "neural_pack" / "torch" / "__init__.py").is_file()
    assert (out / "STORE_BUILD").is_file()
    for name in mod.ASSETS:
        assert (out / "Assets" / name).is_file()
    ns = {"p": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}
    ident = ET.parse(out / "AppxManifest.xml").getroot().find("p:Identity", ns)
    assert ident.get("Name") == "Me.Palimpsest"
    assert ident.get("Publisher") == "CN=Me & Co"          # survives XML escaping
    assert ident.get("Version") == "0.1.0.0"


def test_msix_stage_refuses_a_missing_pack_or_app(tmp_path):
    import importlib.util
    import pytest
    spec = importlib.util.spec_from_file_location("msix_stage", ROOT / "packaging" / "msix_stage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    app, pack = _fake_app(tmp_path)
    (pack / "torch" / "__init__.py").unlink()
    with pytest.raises(FileNotFoundError):
        mod.stage(app, pack, tmp_path / "o", identity="a", publisher="CN=a", publisher_display="a", version="1.2.3")
    with pytest.raises(ValueError):
        mod.store_version("1.2")
    assert mod.store_version("1.2.3.0") == "1.2.3.0"
