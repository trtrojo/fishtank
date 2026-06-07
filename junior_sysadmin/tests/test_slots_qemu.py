"""Real-QEMU slot smoke test. Skipped when qemu is absent. Verifies the overlay
backing chain (relative), that a slot boots on the inner socket/mcast network
with QMP responding, and that reset rebuilds the overlay — no guest OS needed."""

import shutil
import subprocess
import time

import pytest

from junior_sysadmin import goldens, projects, sessions, slots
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


def _ready_golden(workspace, idx, rt):
    iso = workspace.parent / "winxp.iso"
    iso.write_text("not-a-real-iso")
    g = goldens.create_golden(workspace, "demo", "WinXP", iso, 1, idx, rt)
    # Inject tcg accel and -S (freeze CPU pre-launch) so QMP responds immediately
    # without needing a guest OS.
    root, lab, gs = goldens._load(workspace, "demo")
    gs[0].qemu.extra_args = ["-accel", "tcg", "-S"]
    goldens._save(root, lab, gs)
    return goldens.finalize(workspace, "demo", g.id, idx, rt,
                            confirm_generalized=True)


def test_deploy_overlay_backing_chain(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    g = _ready_golden(workspace, idx, rt)
    s = slots.create_slot(workspace, "demo", "ws01", g.id, idx, hostname="WS01")
    s = slots.deploy_slot(workspace, "demo", s.id, idx, rt)
    root = workspace / "projects" / "demo"
    info = subprocess.run(
        ["qemu-img", "info", "--backing-chain", str(root / s.deploy.overlay)],
        capture_output=True, text=True, check=True).stdout
    assert "overlay.qcow2" in info and "goldens/winxp.qcow2" in info
    # the stored backing reference is RELATIVE (portable across relocation)
    assert "../../goldens/winxp.qcow2" in info


def test_slot_boots_on_inner_net_and_reset(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    g = _ready_golden(workspace, idx, rt)
    s = slots.create_slot(workspace, "demo", "ws01", g.id, idx, hostname="WS01")
    s = slots.deploy_slot(workspace, "demo", s.id, idx, rt)
    root = workspace / "projects" / "demo"
    session = slots.start_slot(workspace, "demo", s.id, idx, rt)
    qmp = sessions.qmp_path(root, s.id)
    try:
        assert _wait(lambda: qmp.exists())
        assert sessions.reconcile(root, s.id, rt) == sessions.RunStatus.RUNNING
        resp = rt.qmp_execute(qmp, "query-status")
        assert "return" in resp
    finally:
        slots.stop_slot(workspace, "demo", s.id, idx, rt, force=True)
    assert _wait(lambda: sessions.reconcile(root, s.id, rt) == sessions.RunStatus.STOPPED)
    s2 = slots.reset_slot(workspace, "demo", s.id, idx, rt)
    assert s2.deploy.first_boot_done is False
    assert (root / s2.deploy.overlay).exists()
