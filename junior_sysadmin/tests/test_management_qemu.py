"""Real-QEMU management-VM smoke test. Skipped when qemu is absent. Boots a
dual-NIC (inner socket/mcast + external user NAT) persistent VM and verifies QMP
+ that stop preserves the persistent disk."""

import shutil
import time

import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.runtime import QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def test_mvm_boots_dual_nic_and_disk_persists(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    iso = tmp_path / "x.iso"; iso.write_text("x")
    # accel=tcg via extra_args on the mvm so a diskless boot runs under tcg
    m = management.create_mvm(workspace, "demo", "dc01", idx, rt, install_iso=iso,
                              disk_size_gb=1, external_nic={"mode": "user"})
    # inject tcg accel for the headless test environment
    root, lab, ms = management._load(workspace, "demo")
    ms[0].qemu.extra_args = ["-accel", "tcg"]
    management._save(root, lab, ms)

    session = management.start_mvm(workspace, "demo", m.id, idx, rt)
    root = workspace / "projects" / "demo"
    try:
        qmp = sessions.qmp_path(root, m.id)
        assert _wait(lambda: qmp.exists())
        assert sessions.reconcile(root, m.id, rt) == sessions.RunStatus.RUNNING
        assert "return" in rt.qmp_execute(qmp, "query-status")
    finally:
        management.stop_mvm(workspace, "demo", m.id, idx, rt, force=True)
    assert _wait(lambda: sessions.reconcile(root, m.id, rt) == sessions.RunStatus.STOPPED)
    assert (root / m.active_disk).exists()      # persistent disk survives stop
