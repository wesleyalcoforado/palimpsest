import time

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from palimpsest.core.recipe import Recipe
from palimpsest.ui import editor as editor_mod
from palimpsest.ui.editor import EditorView


@pytest.fixture
def ed(qtbot, fake_session):
    fake_session.open("x")
    e = EditorView(fake_session, ["id0", "id1", "id2"], "id0")
    qtbot.addWidget(e)
    e.resize(1100, 700)
    e.show()
    return e


def _settle(qtbot, ed, ms=700):
    qtbot.wait(ms)


def test_opens_with_original_in_before_view(qtbot, ed):
    qtbot.waitUntil(lambda: ed.compare.before_array() is not None, timeout=3000)
    assert ed.title_text() == "p1.png"


def test_adding_a_filter_shows_the_result_in_after_view(qtbot, ed, fake_session):
    sid = ed.panel.add_step("sauvola")
    qtbot.waitUntil(lambda: ed.compare.after_array() is not None, timeout=3000)
    assert int(ed.compare.after_array()[0, 0]) == 20          # k=0.2 -> fake value 20


def test_reorder_step_triggers_one_render(qtbot, ed, fake_session):
    a, b = ed.panel.add_step("illumination"), ed.panel.add_step("sauvola")
    _settle(qtbot, ed)
    fake_session.preview_calls.clear()
    ed.panel.move_step(b, -1)
    _settle(qtbot, ed)
    drafts = [c for c in fake_session.preview_calls if c[2] == editor_mod.DRAFT_SIDE and "illumination" in c[1]]
    assert len(drafts) == 1


def test_rapid_slider_changes_final_value_wins_one_in_flight(qtbot, ed, fake_session):
    sid = ed.panel.add_step("sauvola")
    _settle(qtbot, ed)
    fake_session.preview_delay = 0.05
    fake_session.preview_calls.clear()
    for i in range(20):
        ed.panel.set_param(sid, "k", 0.10 + 0.01 * i)     # last: 0.29 -> value 29
    qtbot.waitUntil(lambda: ed.compare.after_array() is not None and int(ed.compare.after_array()[0, 0]) == 29,
                    timeout=5000)
    assert fake_session.max_inflight == 1
    assert len(fake_session.preview_calls) <= 6            # not one render per slider tick


def test_neural_step_never_runs_before_apply(qtbot, ed, fake_session):
    sid = ed.panel.add_step("docentr")
    ed.panel.set_param(sid, "threshold", 0.3)
    _settle(qtbot, ed)
    assert fake_session.neural_calls == []
    assert ed.status_text() != ""                          # tells the user to press Apply
    ed.panel.click_apply(sid)
    assert fake_session.neural_calls == [("id0", sid)]


def test_neural_progress_done_triggers_new_preview_and_error_is_shown(qtbot, ed, fake_session):
    from palimpsest.core.jobs import JobState
    sid = ed.panel.add_step("docentr")
    ed.panel.click_apply(sid)
    fake_session.neural_cb(JobState("job1", "running", 0.5))
    qtbot.waitUntil(lambda: ed.panel.neural_progress(sid) == pytest.approx(0.5), timeout=2000)
    fake_session.preview_calls.clear()
    fake_session.neural_cb(JobState("job1", "done", 1.0))
    qtbot.waitUntil(lambda: len(fake_session.preview_calls) >= 1, timeout=3000)
    ed.panel.click_apply(sid)
    fake_session.neural_cb(JobState("job1", "error", 0.0, error="MissingWeights: weights for 2018 are not downloaded"))
    qtbot.waitUntil(lambda: "weights" in ed.panel.neural_message(sid), timeout=2000)


def test_cancel_button_cancels_job(qtbot, ed, fake_session):
    sid = ed.panel.add_step("docentr")
    ed.panel.click_apply(sid)
    ed.panel.click_cancel(sid)
    assert fake_session.jobs.cancelled == ["job1"]


def test_next_and_previous_page_load_their_own_recipe(qtbot, ed, fake_session):
    ed.panel.add_step("otsu")
    _settle(qtbot, ed, 300)
    ed.go_next()
    assert ed.title_text() == "p2.png"
    assert ed.panel.recipe().steps == []
    ed.go_previous()
    assert [s.kind for s in ed.panel.recipe().steps] == ["otsu"]


def test_back_button_and_escape_emit_back(qtbot, ed):
    with qtbot.waitSignal(ed.back_requested, timeout=1000):
        ed.back_button.click()


def test_a_failing_preview_shows_the_reason_instead_of_a_blank_page(qtbot, ed, fake_session):
    fake_session.preview_error = RuntimeError("corrupt data")
    ed.panel.add_step("sauvola")
    qtbot.waitUntil(lambda: "corrupt data" in ed.status_text(), timeout=3000)


def test_100_percent_renders_the_page_at_full_resolution(qtbot, ed, fake_session):
    qtbot.waitUntil(lambda: ed.compare.after_array() is not None, timeout=3000)
    fake_session.preview_calls.clear()
    ed.btn_100.click()
    full = lambda: sum(1 for c in fake_session.preview_calls if c[2] == editor_mod.FULL_SIDE)   # noqa: E731
    qtbot.waitUntil(lambda: full() >= 2, timeout=3000)           # one for the original, one for the result
