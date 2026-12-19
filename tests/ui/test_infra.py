import pytest
from PySide6.QtGui import QColor

from palimpsest.ui import i18n, icons, prefs


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


def test_tr_returns_the_source_text_in_english_and_the_catalog_text_in_portuguese():
    assert i18n.tr("Library") == "Library"
    i18n.set_language("pt")
    assert i18n.tr("Library") == "Biblioteca"
    assert i18n.tr("a string nobody translated") == "a string nobody translated"


def test_unknown_language_is_rejected():
    with pytest.raises(ValueError):
        i18n.set_language("xx")


def test_core_errors_are_translated_by_pattern_and_keep_their_details():
    i18n.set_language("pt")
    out = i18n.tr_error("no images in /data/scans")
    assert "/data/scans" in out and out != "no images in /data/scans"
    assert i18n.tr_error("something unexpected") == "something unexpected"
    i18n.set_language("en")
    assert i18n.tr_error("no images in /x") == "no images in /x"


def test_preferences_roundtrip_in_a_file(tmp_path):
    prefs.use_file(tmp_path / "p.ini")
    assert prefs.get("strip", "vertical") == "vertical"
    prefs.set("strip", "horizontal")
    prefs.set("collapsed", True)
    assert prefs.get("strip", "vertical") == "horizontal"
    assert prefs.get_bool("collapsed", False) is True
    prefs.use_file(tmp_path / "p.ini")                      # a fresh handle reads the same file
    assert prefs.get("strip", "vertical") == "horizontal"


def test_icons_are_tinted_and_missing_names_fail_loudly(qtbot):
    ic = icons.icon("eye", "#ff0000", 24)
    img = ic.pixmap(24, 24).toImage()
    reds = [img.pixelColor(x, y) for x in range(24) for y in range(24) if img.pixelColor(x, y).alpha() > 200]
    assert reds and all(c.red() > 200 and c.green() < 60 for c in reds)
    with pytest.raises(FileNotFoundError):
        icons.icon("does-not-exist")


def test_every_icon_used_in_the_ui_exists():
    import re
    from pathlib import Path
    root = Path(icons.__file__).parent
    names = set()
    for f in root.glob("*.py"):
        names |= set(re.findall(r'icons?\.icon\("([a-z0-9-]+)"|\bico\("([a-z0-9-]+)"', f.read_text(encoding="utf-8")) and
                     [a or b for a, b in re.findall(r'icons?\.icon\("([a-z0-9-]+)"|\bico\("([a-z0-9-]+)"', f.read_text(encoding="utf-8"))])
    for n in names:
        assert (root / "assets" / "icons" / f"{n}.svg").exists(), n
