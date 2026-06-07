# tests/test_management_runtime.py
import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    rt = FakeRuntime()
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt,
                              install_iso=iso, ram_mb=2048, cpu=2,
                              external_nic={"mode": "user"})
    return workspace, idx, rt, m


def test_start_boots_dual_nic_with_persistent_disk(env):
    workspace, idx, rt, m = env
    session = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    spec = rt.launched[session["pid"]]
    assert spec.name == f"junior:{m.id}"
    assert spec.disk.endswith("management/dc01/active.qcow2")
    assert spec.mac == m.inner_nic_mac
    assert spec.inner_mcast and spec.inner_port      # inner segment
    assert spec.external_nic == "user"               # external NAT NIC
    assert spec.cd_iso.endswith("win2003.iso")       # install CD mounted
    assert spec.cd_boot is True                  # install CD boots first
    assert spec.ram_mb == 2048 and spec.cpu == 2
    assert management.mvm_status(workspace, "corp-lab", m.id, rt)["running"] is True


def test_start_idempotent(env):
    workspace, idx, rt, m = env
    a = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    b = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert a["pid"] == b["pid"]
    assert len(rt.launched) == 1


def test_stop_preserves_persistent_disk(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    management.stop_mvm(workspace, "corp-lab", m.id, idx, rt, force=True)
    assert management.mvm_status(workspace, "corp-lab", m.id, rt)["running"] is False
    assert (root / m.active_disk).exists()           # persistent disk NOT deleted


def test_no_external_nic_when_none(env):
    workspace, idx, rt, m = env
    management.edit_mvm(workspace, "corp-lab", m.id, idx, external_nic=None)
    session = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert rt.launched[session["pid"]].external_nic is None


def test_reconcile_all_tolerates_empty(tmp_path):
    rt = FakeRuntime()
    management.reconcile_all(tmp_path / "workspace", rt)   # no projects dir
