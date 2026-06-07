import pytest

from junior_sysadmin import paths


def test_lab_root_is_under_projects(tmp_path):
    root = paths.lab_root(tmp_path, "corp-lab")
    assert root == tmp_path / "projects" / "corp-lab"


def test_resolve_inside_ok(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    target = paths.resolve(root, "goldens/winxp.qcow2")
    assert target == (root / "goldens" / "winxp.qcow2").resolve()


def test_resolve_escape_rejected(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    with pytest.raises(ValueError):
        paths.resolve(root, "../outside.qcow2")


def test_relativize_roundtrip(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    target = root / "slots" / "ws01" / "overlay.qcow2"
    rel = paths.relativize(root, target)
    assert rel == "slots/ws01/overlay.qcow2"
    assert paths.resolve(root, rel) == target.resolve()
