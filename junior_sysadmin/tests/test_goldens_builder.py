import pytest

from junior_sysadmin import goldens, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.models import DRAFT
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


def test_start_builder_launches_with_cd_and_marker(env):
    workspace, idx, rt, g = env
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    assert session["vnc_port"] >= 5901
    spec = rt.launched[session["pid"]]
    assert spec.name == f"junior:{g.id}"
    assert spec.cd_iso.endswith("winxp.iso")
    assert spec.cd_boot is True                  # installer boots from the CD
    assert spec.disk.endswith(g.builder.disk)
    assert goldens.golden_status(workspace, "corp-lab", g.id, rt)["running"] is True
    assert any(e["operation"] == "golden.builder.start" for e in idx.list_events())


def test_start_builder_idempotent_when_already_running(env):
    workspace, idx, rt, g = env
    s1 = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    s2 = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    assert s1["pid"] == s2["pid"]
    assert len(rt.launched) == 1


def test_start_builder_rejects_non_draft(env):
    workspace, idx, rt, g = env
    root, lab, gs = goldens._load(workspace, "corp-lab")
    gs[0].state = "ready"
    goldens._save(root, lab, gs)
    with pytest.raises(goldens.GoldenStateError):
        goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)


def test_stop_builder_force_terminates(env):
    workspace, idx, rt, g = env
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    goldens.stop_builder(workspace, "corp-lab", g.id, idx, rt, force=True)
    assert (session["pid"], True) in rt.terminated
    assert goldens.golden_status(workspace, "corp-lab", g.id, rt)["running"] is False


def test_golden_status_for_stopped(env):
    workspace, idx, rt, g = env
    st = goldens.golden_status(workspace, "corp-lab", g.id, rt)
    assert st["state"] == DRAFT
    assert st["running"] is False
    assert st["session"] is None
