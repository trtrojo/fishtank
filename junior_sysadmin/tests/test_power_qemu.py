"""Real-QEMU power-channel smoke test. Skipped when qemu is absent. Boots a real
diskless VM (firmware, 'running') and exercises QMP power actions."""

import shutil
import time

import pytest

from junior_sysadmin import power, sessions
from junior_sysadmin.runtime import LaunchSpec, QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None,
    reason="qemu not installed",
)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def _status(rt, qmp):
    return rt.qmp_execute(qmp, "query-status")["return"]["status"]


def test_power_pause_resume_reboot_cad_off(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)
    spec = LaunchSpec(name="junior:pwr_01", disk=str(disk),
                      vnc_display=0, qmp_path="", accel="tcg")
    sess = sessions.start_session(tmp_path, "pwr_01", spec, rt)
    qmp = sessions.qmp_path(tmp_path, "pwr_01")
    try:
        assert _wait(lambda: qmp.exists()), "qmp socket never appeared"
        # diskless VM is 'running' (firmware loop)
        assert _wait(lambda: _status(rt, qmp) == "running")

        power.power_action(tmp_path, "pwr_01", rt, "pause")
        assert _wait(lambda: _status(rt, qmp) == "paused")

        power.power_action(tmp_path, "pwr_01", rt, "resume")
        assert _wait(lambda: _status(rt, qmp) == "running")

        # reboot + Ctrl+Alt+Del must be accepted by QEMU without error
        power.power_action(tmp_path, "pwr_01", rt, "reboot")
        power.power_action(tmp_path, "pwr_01", rt, "cad")
        assert _wait(lambda: _status(rt, qmp) == "running")
    finally:
        power.power_action(tmp_path, "pwr_01", rt, "off")

    assert _wait(lambda: not rt.process_alive(sess["pid"]))
    assert sessions.reconcile(tmp_path, "pwr_01", rt) == sessions.RunStatus.STOPPED
