import sys

from palimpsest.ui import macos


def test_set_app_name_never_raises_and_reports_support():
    assert macos.set_app_name("Palimpsest") is (sys.platform == "darwin")


def test_set_display_name_never_raises(qtbot):
    assert isinstance(macos.set_display_name("Palimpsest"), bool)
    if sys.platform != "darwin":
        assert macos.set_display_name("Palimpsest") is False
