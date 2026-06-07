"""Real-QEMU smoke tests. Skipped automatically when qemu is not installed.
They verify the actual qemu-img / qemu-system / QMP / reconciliation plumbing
without needing a guest OS."""

import shutil
import subprocess
import time

import pytest

from junior_sysadmin import sessions
from junior_sysadmin.runtime import LaunchSpec, QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def test_create_disk_and_info(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)
    assert disk.exists()
    out = subprocess.run(["qemu-img", "info", str(disk)],
                         capture_output=True, text=True, check=True).stdout
    assert "qcow2" in out


def test_seal_produces_standalone_qcow2(tmp_path):
    rt = QemuRuntime()
    src = tmp_path / "src.qcow2"
    rt.create_disk(src, 1)
    dst = tmp_path / "sealed.qcow2"
    rt.seal(src, dst)
    assert dst.exists()
    out = subprocess.run(["qemu-img", "info", str(dst)],
                         capture_output=True, text=True, check=True).stdout
    assert "qcow2" in out
    assert "backing file" not in out   # a sealed image is standalone, not an overlay


def test_launch_qmp_reconcile_and_stop(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)

    spec = LaunchSpec(
        name="junior:smoke_01",
        disk=str(disk), vnc_display=0, qmp_path="",
        accel="tcg", extra_args=["-S"],   # tcg for portability; -S freezes CPU
    )
    session = sessions.start_session(tmp_path, "smoke_01", spec, rt)
    try:
        deadline = time.time() + 10
        while not (tmp_path / "run" / "smoke_01.qmp").exists() and time.time() < deadline:
            time.sleep(0.1)

        assert (tmp_path / "run" / "smoke_01.qmp").exists(), "QMP socket did not appear"

        assert sessions.reconcile(tmp_path, "smoke_01", rt) == sessions.RunStatus.RUNNING

        resp = rt.qmp_execute(tmp_path / "run" / "smoke_01.qmp", "query-status")
        assert resp["return"]["status"] == "prelaunch"   # -S freezes the CPU pre-launch
    finally:
        sessions.stop_session(tmp_path, "smoke_01", rt, force=True)

    deadline = time.time() + 10
    while rt.process_alive(session["pid"]) and time.time() < deadline:
        time.sleep(0.1)
    assert not rt.process_alive(session["pid"]), "qemu did not exit after force stop"
    assert sessions.reconcile(tmp_path, "smoke_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "smoke_01.json").exists()
