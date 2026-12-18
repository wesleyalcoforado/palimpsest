from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt

from palimpsest.core import weights as core_weights
from palimpsest.core.jobs import JobState
from palimpsest.core.pair.align import AlignInfo
from palimpsest.core.recipe import Recipe, Step
from palimpsest.core.session import BatchResult, PairResult
from palimpsest.ui.about import AboutDialog
from palimpsest.ui.batch_dialog import BatchDialog
from palimpsest.ui.export_dialog import ExportDialog
from palimpsest.ui.pair_dialog import PairDialog
from palimpsest.ui.weights_dialog import WeightsDialog


# ---- weights ---------------------------------------------------------------------------------
def test_dialog_shows_licence_and_credit(qtbot, fake_session):
    d = WeightsDialog(fake_session.weights)
    qtbot.addWidget(d)
    text = d.licence_text()
    assert "CC BY-NC 4.0" in text and "Souibgui" in text and "DocEnTr" in text
    assert "non-commercial" in text.lower()


def test_download_button_disabled_until_acknowledged(qtbot, fake_session):
    d = WeightsDialog(fake_session.weights)
    qtbot.addWidget(d)
    assert not d.download_button.isEnabled()
    d.ack_checkbox.setChecked(True)
    assert d.download_button.isEnabled()
    d.ack_checkbox.setChecked(False)
    assert not d.download_button.isEnabled()


def test_acknowledging_stores_the_ack_then_downloads(qtbot, fake_session):
    w = fake_session.weights
    d = WeightsDialog(w)
    qtbot.addWidget(d)
    d.ack_checkbox.setChecked(True)
    d.download_button.click()
    qtbot.waitUntil(lambda: "ready" in d.status_text().lower(), timeout=5000)
    assert w.acks == 1 and w.downloads == [core_weights.checkpoint_filename("2018")]


def test_already_acknowledged_is_prechecked(qtbot, fake_session):
    w = fake_session.weights
    w.ack = True
    d = WeightsDialog(w)
    qtbot.addWidget(d)
    assert d.ack_checkbox.isChecked() and d.download_button.isEnabled()


def test_download_fetches_the_pack_too_when_it_is_missing(qtbot, fake_session):
    w = fake_session.weights
    w.pack = "missing"
    d = WeightsDialog(w)
    qtbot.addWidget(d)
    d.ack_checkbox.setChecked(True)
    d.download_button.click()
    qtbot.waitUntil(lambda: "ready" in d.status_text().lower(), timeout=5000)
    assert w.pack_downloads == 1 and w.downloads == [core_weights.FILENAME]


def test_download_error_is_shown(qtbot, fake_session):
    w = fake_session.weights
    w.ack = True
    w.fail = core_weights.CatalogUnavailable("cannot fetch the download list; check your connection or import the file")
    d = WeightsDialog(w)
    qtbot.addWidget(d)
    d.download_button.click()
    qtbot.waitUntil(lambda: "download list" in d.status_text().lower(), timeout=5000)
    assert d.download_button.isEnabled()


def test_import_file_calls_the_manager(qtbot, fake_session, tmp_path):
    w = fake_session.weights
    d = WeightsDialog(w)
    qtbot.addWidget(d)
    f = tmp_path / "w.pt"
    f.write_bytes(b"x")
    d.import_from(f)
    qtbot.waitUntil(lambda: bool(w.imports), timeout=5000)
    assert w.imports == [(core_weights.checkpoint_filename("2018"), str(f))]


# ---- about -------------------------------------------------------------------------------------
def test_about_shows_name_version_and_author(qtbot):
    import palimpsest
    d = AboutDialog()
    qtbot.addWidget(d)
    t = d.text()
    assert "Palimpsest" in t and palimpsest.__version__ in t and "Wesley Alcoforado" in t


def test_about_links_to_the_site(qtbot):
    from palimpsest.ui import about
    d = AboutDialog()
    qtbot.addWidget(d)
    assert about.SITE in d.site_label.text() and d.site_label.openExternalLinks()


def test_about_button_asks_for_the_licenses_screen(qtbot):
    d = AboutDialog()
    qtbot.addWidget(d)
    with qtbot.waitSignal(d.licenses_requested):
        d.licenses_button.click()


def test_licenses_screen_credits_every_component_and_the_weights_licence(qtbot):
    from palimpsest.ui.credits import COMPONENTS
    from palimpsest.ui.licenses_dialog import USES, LicensesDialog
    d = LicensesDialog()
    qtbot.addWidget(d)
    assert d.components() == [c[0] for c in COMPONENTS]
    assert set(USES) == {c[0] for c in COMPONENTS}
    texts = " ".join(l.text() for l in d.findChildren(__import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel))
    assert "PySide6" in texts and "LGPL" in texts and "CC BY-NC 4.0" in texts and "DocEnTr" in texts


# ---- pairing -------------------------------------------------------------------------------------
def _pair_dialog(qtbot, fake_session):
    fake_session.open("x")
    d = PairDialog(fake_session, "id0", "id1")
    qtbot.addWidget(d)
    return d


def test_doubtful_alignment_shows_warning(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    fake_session.pair_result = PairResult("id1", None, None, np.zeros((60, 80, 3), np.uint8),
                                          np.zeros((60, 80, 3), np.uint8), AlignInfo(0.1, 0.3, 0.4, 80.0, True))
    d.align_button.click()
    qtbot.waitUntil(lambda: d.info_text() != "", timeout=5000)
    assert "doubtful" in d.warning_text().lower()


def test_good_alignment_shows_no_warning(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.align_button.click()
    qtbot.waitUntil(lambda: d.info_text() != "", timeout=5000)
    assert d.warning_text() == ""
    assert "0.90" in d.info_text()


def test_spread_side_and_gutter_are_passed_through(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.side_combo.setCurrentIndex(1)           # left page of a spread
    d.gutter_spin.setValue(1234)
    d.align_button.click()
    qtbot.waitUntil(lambda: bool(fake_session.pair_calls), timeout=5000)
    assert fake_session.pair_calls[-1] == ("id0", "id1", "left", 1234)


def test_single_sheet_default_and_auto_gutter(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.align_button.click()
    qtbot.waitUntil(lambda: bool(fake_session.pair_calls), timeout=5000)
    assert fake_session.pair_calls[-1] == ("id0", "id1", None, None)


# ---- batch -----------------------------------------------------------------------------------------
def test_batch_summary_lists_skipped_pages(qtbot, fake_session):
    fake_session.open("x")
    fake_session.recipes["id0"] = Recipe([Step("p", "showthrough", {"k": 0.25, "sigma": 3})])
    d = BatchDialog(fake_session, "id0", selected_ids=["id0"], all_ids=["id0", "id1", "id2"])
    qtbot.addWidget(d)
    d.rb_all.setChecked(True)
    d.run_button.click()
    assert fake_session.batch_calls == [["id0", "id1", "id2"]]
    assert fake_session.replicated[0][1] == ["id1", "id2"] or fake_session.replicated[0][1] == ["id0", "id1", "id2"]
    fake_session.batch_cb(JobState("jobB", "done", 1.0, BatchResult(["id0", "id1", "id2"], ["id1", "id2"])))
    qtbot.waitUntil(lambda: "p2.png" in d.summary_text(), timeout=2000)
    assert "p3.png" in d.summary_text() and "p1.png" not in d.summary_text()


def test_batch_defaults_to_selection(qtbot, fake_session):
    fake_session.open("x")
    d = BatchDialog(fake_session, "id0", selected_ids=["id1"], all_ids=["id0", "id1", "id2"])
    qtbot.addWidget(d)
    assert d.rb_selected.isChecked()
    d.run_button.click()
    assert fake_session.batch_calls == [["id1"]]


# ---- export ---------------------------------------------------------------------------------------------
def test_unsafe_workspace_shows_error_and_does_not_export(qtbot, fake_session):
    fake_session.open("x")
    d = ExportDialog(fake_session, ["id0"])
    qtbot.addWidget(d)
    d.set_workspace(str(fake_session.dir))          # the folder that holds the originals
    d.click_export()
    assert "overlaps" in d.message_text()
    assert fake_session.export_calls == []


def test_export_calls_session_with_kind_and_workspace(qtbot, fake_session, tmp_path):
    fake_session.open("x")
    d = ExportDialog(fake_session, ["id0", "id1"])
    qtbot.addWidget(d)
    d.set_workspace(str(tmp_path / "out"))
    d.rb_pdf.setChecked(True)
    d.click_export()
    assert fake_session.export_calls == [(["id0", "id1"], str(tmp_path / "out"), "pdf", "png")]


def test_export_done_and_error_are_reported(qtbot, fake_session, tmp_path):
    fake_session.open("x")
    d = ExportDialog(fake_session, ["id0"])
    qtbot.addWidget(d)
    d.set_workspace(str(tmp_path / "out"))
    d.click_export()
    fake_session.export_cb(JobState("jobE", "done", 1.0, {"outputs": [tmp_path / "out" / "export.pdf"],
                                                          "skipped_unpaired": ["id0"]}))
    qtbot.waitUntil(lambda: "export.pdf" in d.message_text(), timeout=2000)
    assert "p1.png" in d.message_text()               # skipped show-through listed by name
    d.click_export()
    fake_session.export_cb(JobState("jobE", "error", 0.0, error="ExportError: p1.png: apply the neural filter"))
    qtbot.waitUntil(lambda: "apply the neural filter" in d.message_text(), timeout=2000)


def test_swap_button_exchanges_recto_and_verso(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.swap_button.click()
    d.align_button.click()
    qtbot.waitUntil(lambda: bool(fake_session.pair_calls), timeout=5000)
    assert fake_session.pair_calls[-1][:2] == ("id1", "id0")


def test_unticking_crop_clears_the_crops_again(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.crop_check.setChecked(True)
    d.align_button.click()
    qtbot.waitUntil(lambda: bool(fake_session.crops), timeout=5000)
    d.crop_check.setChecked(False)
    d.align_button.click()
    qtbot.waitUntil(lambda: len(fake_session.pair_calls) == 2, timeout=5000)
    assert fake_session.crops == {}


def test_remove_pairing_button_unpairs_the_recto(qtbot, fake_session):
    d = _pair_dialog(qtbot, fake_session)
    d.unpair_button.click()
    assert fake_session.unpaired == ["id0"]
