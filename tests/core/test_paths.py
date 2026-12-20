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


def _frozen(monkeypatch, app_dir):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "Palimpsest.exe"))
    monkeypatch.delenv("PALIMPSEST_PACK_DIR", raising=False)


def test_source_run_is_not_a_store_build_and_has_no_bundled_pack():
    assert paths.is_store_build() is False
    assert paths.bundled_pack_dir() is None


def test_a_pack_bundled_with_the_app_wins_over_the_downloaded_one(monkeypatch, tmp_path):
    (tmp_path / "neural_pack" / "torch").mkdir(parents=True)
    (tmp_path / "neural_pack" / "torch" / "__init__.py").write_text("")
    _frozen(monkeypatch, tmp_path)
    assert paths.bundled_pack_dir() == tmp_path / "neural_pack"
    assert paths.neural_pack_dir() == tmp_path / "neural_pack"


def test_an_incomplete_bundled_pack_is_ignored(monkeypatch, tmp_path):
    (tmp_path / "neural_pack").mkdir()
    _frozen(monkeypatch, tmp_path)
    assert paths.bundled_pack_dir() is None
    assert paths.neural_pack_dir().parent != tmp_path


def test_store_marker_next_to_the_executable(monkeypatch, tmp_path):
    _frozen(monkeypatch, tmp_path)
    assert paths.is_store_build() is False
    (tmp_path / "STORE_BUILD").write_text("")
    assert paths.is_store_build() is True
