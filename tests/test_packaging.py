import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "packaging" / "gen_hidden_imports.py"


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
