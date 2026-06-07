import pytest

from junior_sysadmin import management, projects
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "win2003.iso"
    iso.write_text("iso")
    return workspace, idx, FakeRuntime(), iso


def test_create_mvm_persistent_disk_and_identity(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt,
                              install_iso=iso, disk_size_gb=20,
                              external_nic={"mode": "user"})
    root = workspace / "projects" / "corp-lab"
    assert m.name == "dc01"
    assert m.active_disk == "management/dc01/active.qcow2"
    assert (root / m.active_disk).exists()
    assert m.inner_nic_mac.startswith("52:54:")
    assert m.external_nic == {"mode": "user"}
    assert m.cd and m.cd.startswith("isos/")
    assert (root / m.cd).exists()
    assert m.current_parent is None and m.snapshots == []
    assert any(e["operation"] == "mvm.create" for e in idx.list_events())


def test_mvm_mac_in_high_range_disjoint_from_slots(env):
    workspace, idx, rt, iso = env
    a = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    b = management.create_mvm(workspace, "corp-lab", "dc02", idx, rt, install_iso=iso)
    for m in (a, b):
        octets = m.inner_nic_mac.split(":")
        idx_val = (int(octets[4], 16) << 8) | int(octets[5], 16)
        assert idx_val >= 0x8000
    assert a.inner_nic_mac != b.inner_nic_mac


def test_create_duplicate_name_rejected(env):
    workspace, idx, rt, iso = env
    management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    with pytest.raises(management.MgmtExistsError):
        management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)


def test_edit_external_nic_and_cd(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    out = management.edit_mvm(workspace, "corp-lab", m.id, idx,
                              external_nic=None, cd=None,
                              hardware={"ram_mb": 4096})
    assert out.external_nic is None and out.cd is None
    assert out.hardware.ram_mb == 4096


def test_delete_mvm_removes_dir(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    root = workspace / "projects" / "corp-lab"
    management.delete_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert not (root / "management" / "dc01").exists()
    _, lab, ms = management._load(workspace, "corp-lab")
    assert ms == []
