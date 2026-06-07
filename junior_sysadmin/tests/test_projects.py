import pytest

from junior_sysadmin import paths, projects
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import read_lab


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    return workspace, idx


def test_create_writes_manifest_events_and_index(env):
    workspace, idx = env
    lab = projects.create_project(workspace, "Corp Lab", idx,
                                  now_iso="2026-06-06T12:00:00Z")
    root = paths.lab_root(workspace, "corp-lab")
    # Manifest on disk and returned object agree.
    assert read_lab(root) == lab
    assert lab.project.slug == "corp-lab"
    # Portable network params derived and stored.
    assert lab.project.network.mcast_address.startswith("239.")
    assert lab.project.network.mac_prefix.startswith("52:54:")
    # events.jsonl seeded with a create event.
    assert (root / "events.jsonl").exists()
    # Index reflects it.
    rows = idx.list_projects()
    assert [r["slug"] for r in rows] == ["corp-lab"]
    assert any(e["operation"] == "project.create" for e in idx.list_events())


def test_create_duplicate_rejected(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    with pytest.raises(projects.ProjectExistsError):
        projects.create_project(workspace, "Corp Lab", idx)


def test_get_project_returns_lab(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    lab = projects.get_project(workspace, "corp-lab")
    assert lab.project.name == "Corp Lab"


def test_get_missing_raises(env):
    workspace, idx = env
    with pytest.raises(projects.ProjectNotFoundError):
        projects.get_project(workspace, "nope")


def test_delete_removes_dir_and_index_row(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    projects.delete_project(workspace, "corp-lab", idx)
    assert not paths.lab_root(workspace, "corp-lab").exists()
    assert idx.list_projects() == []
    assert any(e["operation"] == "project.delete" for e in idx.list_events())


def test_delete_missing_raises(env):
    workspace, idx = env
    with pytest.raises(projects.ProjectNotFoundError):
        projects.delete_project(workspace, "nope", idx)


def test_create_over_leftover_empty_dir(env):
    workspace, idx = env
    # Simulate a leftover empty dir from a prior failed create.
    paths.lab_root(workspace, "corp-lab").mkdir(parents=True)
    lab = projects.create_project(workspace, "Corp Lab", idx)
    assert lab.project.slug == "corp-lab"
    assert read_lab(paths.lab_root(workspace, "corp-lab")) == lab
