import subprocess
import sys
from pathlib import Path

from palimpsest.core import paths


def test_cache_dir_exists_and_is_not_cwd():
    d = paths.cache_dir()
    assert d.is_dir()
    assert d.resolve() != Path.cwd().resolve()


def test_core_does_not_import_qt():
    code = (
        "import pkgutil, importlib, sys, palimpsest.core as c\n"
        "for m in pkgutil.walk_packages(c.__path__, 'palimpsest.core.'):\n"
        "    if 'third_party' in m.name: continue   # vendored model code imports torch (neural group only)\n"
        "    importlib.import_module(m.name)\n"
        "assert 'PySide6' not in sys.modules, 'core imported Qt'\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_neural_pack_dir_can_be_overridden_by_environment(monkeypatch, tmp_path):
    from palimpsest.core import paths
    assert paths.neural_pack_dir().name == "neural_pack"
    monkeypatch.setenv("PALIMPSEST_PACK_DIR", str(tmp_path / "elsewhere"))
    assert paths.neural_pack_dir() == tmp_path / "elsewhere"
