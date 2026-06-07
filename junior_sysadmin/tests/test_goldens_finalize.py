import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.models import READY
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    return workspace, idx, rt, g


def test_finalize_requires_confirmation(env):
    workspace, idx, rt, g = env
    with pytest.raises(goldens.GoldenStateError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=False)


def test_finalize_blocked_while_builder_running(env):
    workspace, idx, rt, g = env
    goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    with pytest.raises(goldens.GoldenStateError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=True)


def test_finalize_seals_and_marks_ready(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    builder_disk = root / g.builder.disk
    out = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                           confirm_generalized=True)
    assert out.state == READY
    assert out.generalized is True
    assert out.disk == "goldens/winxp.qcow2"
    assert out.builder is None
    assert (root / "goldens" / "winxp.qcow2").exists()
    assert not builder_disk.exists()
    assert rt.sealed and rt.sealed[-1][1].endswith("goldens/winxp.qcow2.tmp")
    assert any(e["operation"] == "golden.finalize" for e in idx.list_events())


def test_finalize_failure_reverts_to_draft_and_keeps_builder(env, monkeypatch):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"

    def boom(src, dst):
        raise RuntimeError("convert failed")

    monkeypatch.setattr(rt, "seal", boom)
    with pytest.raises(RuntimeError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=True)
    root2, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs[0].state == "draft"
    assert (root / g.builder.disk).exists()
    assert not (root / "goldens" / "winxp.qcow2").exists()
    assert not (root / "goldens" / "winxp.qcow2.tmp").exists()
    assert any(e["status"] == "error" for e in idx.list_events())
