import pytest

from palimpsest.core import project


def test_workspace_equal_to_originals_folder_rejected(tmp_path):
    orig = tmp_path / "scans"
    orig.mkdir()
    with pytest.raises(project.UnsafeWorkspace):
        project.validate_workspace(orig, [orig / "a.png"])


def test_workspace_containing_originals_rejected(tmp_path):
    orig = tmp_path / "work" / "scans"
    orig.mkdir(parents=True)
    with pytest.raises(project.UnsafeWorkspace):
        project.validate_workspace(tmp_path / "work", [orig])


def test_workspace_inside_originals_rejected(tmp_path):
    orig = tmp_path / "scans"
    (orig / "out").mkdir(parents=True)
    with pytest.raises(project.UnsafeWorkspace):
        project.validate_workspace(orig / "out", [orig])


def test_separate_workspace_accepted(tmp_path):
    orig = tmp_path / "scans"
    orig.mkdir()
    ws = tmp_path / "elsewhere"
    assert project.validate_workspace(ws, [orig]) == ws.resolve()


def test_sibling_with_common_prefix_is_not_confused(tmp_path):
    orig = tmp_path / "scans"
    orig.mkdir()
    project.validate_workspace(tmp_path / "scans-clean", [orig])      # must not raise


def test_project_roundtrip_and_stays_inside_workspace(tmp_path):
    ws = tmp_path / "ws"
    state = {"source": "/x/y", "recipes": {"p1": "[]"}, "pairings": {"p1": {"verso_id": "p2"}}}
    project.save(ws, state)
    assert project.load(ws) == state
    assert [p.name for p in ws.iterdir()] == ["palimpsest.json"]


def test_load_missing_project_returns_none(tmp_path):
    assert project.load(tmp_path / "nothing") is None
