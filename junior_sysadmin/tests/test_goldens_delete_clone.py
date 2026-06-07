import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.models import DRAFT, READY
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


def test_delete_draft_removes_builder_dir(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    assert (root / g.builder.disk).exists()
    goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)
    assert not (root / "builds" / g.builder.build_id).exists()
    _, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs == []
    assert any(e["operation"] == "golden.delete" for e in idx.list_events())


def test_delete_blocked_while_running(env):
    workspace, idx, rt, g = env
    goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    with pytest.raises(goldens.GoldenStateError):
        goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)


def test_delete_ready_removes_sealed_disk(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    assert (root / ready.disk).exists()
    goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)
    assert not (root / ready.disk).exists()
    _, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs == []
    assert any(e["operation"] == "golden.delete" for e in idx.list_events())


def test_clone_to_rebuild_from_ready(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    clone = goldens.clone_to_rebuild(workspace, "corp-lab", ready.id,
                                     "WinXP v2", idx, rt)
    assert clone.id != ready.id
    assert clone.state == DRAFT
    assert clone.builder is not None
    assert (root / clone.builder.disk).exists()
    assert clone.builder.install_iso is None
    _, lab, gs = goldens._load(workspace, "corp-lab")
    src = next(x for x in gs if x.id == ready.id)
    assert src.state == READY and (root / src.disk).exists()
    assert any(e["operation"] == "golden.clone" for e in idx.list_events())
    assert clone.name == "WinXP v2"
    assert clone.slug == "winxp-v2"
    assert clone.hardware.ram_mb == ready.hardware.ram_mb
    assert clone.qemu.nic_model == ready.qemu.nic_model
    assert clone.qemu.extra_args is not ready.qemu.extra_args  # defensive copy


def test_clone_requires_ready_source(env):
    workspace, idx, rt, g = env
    with pytest.raises(goldens.GoldenStateError):
        goldens.clone_to_rebuild(workspace, "corp-lab", g.id, "X", idx, rt)


def test_clone_to_existing_name_rejected(env):
    workspace, idx, rt, g = env
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    # cloning to a name whose slug already exists must be rejected
    with pytest.raises(goldens.GoldenExistsError):
        goldens.clone_to_rebuild(workspace, "corp-lab", ready.id, "WinXP", idx, rt)


def test_delete_golden_blocked_when_slots_bound(env):
    workspace, idx, rt, g = env
    from junior_sysadmin import slots
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    slots.create_slot(workspace, "corp-lab", "ws01", ready.id, idx, hostname="WS01")
    with pytest.raises(goldens.GoldenStateError):
        goldens.delete_golden(workspace, "corp-lab", ready.id, idx, rt)
