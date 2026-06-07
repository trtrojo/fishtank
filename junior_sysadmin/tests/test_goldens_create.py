import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import read_lab
from junior_sysadmin.models import DRAFT
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    return workspace, idx, iso


def test_create_golden_draft_with_builder_disk_and_iso(env):
    workspace, idx, iso = env
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    assert g.state == DRAFT
    assert g.slug == "winxp"
    assert g.disk is None
    assert g.generalized is False
    assert g.builder is not None

    root = workspace / "projects" / "corp-lab"
    assert (root / g.builder.disk).exists()
    assert g.builder.install_iso.startswith("isos/")
    assert (root / g.builder.install_iso).exists()
    lab = read_lab(root)
    assert [Gd["id"] for Gd in lab.goldens] == [g.id]
    assert any(e["operation"] == "golden.create" for e in idx.list_events())


def test_create_golden_requires_existing_project(env):
    workspace, idx, iso = env
    rt = FakeRuntime()
    with pytest.raises(projects.ProjectNotFoundError):
        goldens.create_golden(workspace, "nope", "X", iso, 10, idx, rt)


def test_create_golden_missing_iso_rejected(env):
    workspace, idx, _ = env
    rt = FakeRuntime()
    with pytest.raises(goldens.GoldenError):
        goldens.create_golden(workspace, "corp-lab", "X",
                              workspace / "no.iso", 10, idx, rt)


def test_create_duplicate_golden_name_rejected(env):
    workspace, idx, iso = env
    rt = FakeRuntime()
    goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    with pytest.raises(goldens.GoldenExistsError):
        goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
