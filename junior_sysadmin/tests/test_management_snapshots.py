import pytest

from junior_sysadmin import management, projects
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    rt = FakeRuntime()
    iso = tmp_path / "win.iso"; iso.write_text("iso")
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    return workspace, idx, rt, m


def test_snapshot_freezes_active_and_creates_new_leaf(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    snap = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt,
                                   label="clean", now_iso="2026-06-07T00:00:00Z")
    snap_rel = f"management/dc01/{snap.id}.qcow2"
    assert snap.label == "clean" and snap.parent is None
    assert snap.disk == snap_rel
    assert (root / snap_rel).exists()              # frozen snapshot file
    assert (root / m.active_disk).exists()         # fresh writable leaf
    # the new active overlays the snapshot via a RELATIVE (bare-filename) backing
    assert rt.disks[str(root / m.active_disk)]["backing"] == f"{snap.id}.qcow2"
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert st["current_parent"] == snap.id
    assert [s["id"] for s in st["snapshots"]] == [snap.id]
    assert any(e["operation"] == "mvm.snapshot" for e in idx.list_events())


def test_second_snapshot_chains_parent(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    assert b.parent == a.id                        # linear chain a -> b
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert st["current_parent"] == b.id
    assert {s["id"] for s in st["snapshots"]} == {a.id, b.id}


def test_snapshot_requires_stopped(env):
    workspace, idx, rt, m = env
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    with pytest.raises(management.MgmtStateError):
        management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="x")


def test_restore_rebases_active_to_snapshot_and_branches(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    out = management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id,
                                 now_iso="2026-06-07T01:00:00Z")
    assert out.current_parent == a.id
    # active now overlays A again (relative backing), branching off A
    assert rt.disks[str(root / m.active_disk)]["backing"] == f"{a.id}.qcow2"
    # both snapshots preserved (B kept as a separate branch)
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert {s["id"] for s in st["snapshots"]} == {a.id, b.id}
    assert any(e["operation"] == "mvm.restore" for e in idx.list_events())


def test_restore_unknown_snapshot_raises_not_found(env):
    workspace, idx, rt, m = env
    with pytest.raises(management.MgmtNotFoundError):
        management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, "snp_nope")


def test_restore_requires_stopped(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    with pytest.raises(management.MgmtStateError):
        management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)


def test_delete_leaf_snapshot(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    # restore to A so B is a childless leaf the active no longer overlays
    management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)
    management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id,
                              now_iso="2026-06-07T02:00:00Z")
    assert not (root / b.disk).exists()
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert [s["id"] for s in st["snapshots"]] == [a.id]
    assert any(e["operation"] == "mvm.snapshot.delete" for e in idx.list_events())


def test_delete_rejects_snapshot_with_child(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")  # child of A
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, a.id)


def test_delete_rejects_current_active_parent(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    # active overlays A (current_parent == a) -> not deletable
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, a.id)


def test_protected_snapshot_cannot_be_deleted(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)  # b now a leaf
    out = management.set_snapshot_protected(workspace, "corp-lab", m.id, idx, b.id, True)
    assert out.protected is True
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id)
    # unprotect -> deletable again
    management.set_snapshot_protected(workspace, "corp-lab", m.id, idx, b.id, False)
    management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id)
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert [s["id"] for s in st["snapshots"]] == [a.id]
