"""Real-QEMU snapshot smoke test. Skipped when qemu is absent. Proves the flat
overlay-tree design with real qemu-img: a snapshot freezes the active disk into a
read-only file and a new overlay backs it with a RELATIVE filename, qemu boots the
overlay chain, and restore rewires the active overlay onto an older snapshot while
the other branch stays a valid standalone image."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.runtime import QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def _chain(disk):
    out = subprocess.run(["qemu-img", "info", "--backing-chain",
                          "--output=json", str(disk)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def test_snapshot_chain_boots_and_restore_rewires(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    root = workspace / "projects" / "demo"
    m = management.create_mvm(workspace, "demo", "dc01", idx, rt, disk_size_gb=1)

    a = management.snapshot_mvm(workspace, "demo", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "demo", m.id, idx, rt, label="b")

    # real qemu-img: active -> b -> a -> (base), with RELATIVE bare-filename backing
    chain = _chain(root / m.active_disk)
    assert [Path(e["filename"]).name for e in chain] == \
        ["active.qcow2", f"{b.id}.qcow2", f"{a.id}.qcow2"]
    assert chain[0]["backing-filename"] == f"{b.id}.qcow2"   # relative, portable

    # qemu actually opens the overlay chain (boot under tcg, headless)
    root2, lab, ms = management._load(workspace, "demo")
    ms[0].qemu.extra_args = ["-accel", "tcg"]
    management._save(root2, lab, ms)
    management.start_mvm(workspace, "demo", m.id, idx, rt)
    try:
        qmp = sessions.qmp_path(root, m.id)
        assert _wait(lambda: qmp.exists())
        assert sessions.reconcile(root, m.id, rt) == sessions.RunStatus.RUNNING
    finally:
        management.stop_mvm(workspace, "demo", m.id, idx, rt, force=True)
    assert _wait(lambda: sessions.reconcile(root, m.id, rt) == sessions.RunStatus.STOPPED)

    # restore to A: active now backs A only; branch B stays a valid image
    management.restore_mvm(workspace, "demo", m.id, idx, rt, a.id)
    chain = _chain(root / m.active_disk)
    assert [Path(e["filename"]).name for e in chain] == \
        ["active.qcow2", f"{a.id}.qcow2"]
    subprocess.run(["qemu-img", "check", str(root / b.disk)],
                   check=True, capture_output=True)
