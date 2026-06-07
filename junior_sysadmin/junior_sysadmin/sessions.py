"""Runtime sessions: host-specific run files + the single reconciliation
mechanism. A VM is "running" iff its recorded PID is alive AND that process's
cmdline carries the ownership marker. Run files live under <lab>/run/ and are
excluded from the portable set (PLAN.md: Lab Portability)."""

from __future__ import annotations

import dataclasses
import json
import socket
from enum import Enum
from pathlib import Path

from .runtime import LaunchSpec, Runtime

RUN_DIRNAME = "run"


class RunStatus(str, Enum):
    RUNNING = "running"
    STOPPED = "stopped"


def run_dir(lab_root: Path) -> Path:
    return Path(lab_root) / RUN_DIRNAME


def session_file(lab_root: Path, vm_id: str) -> Path:
    return run_dir(lab_root) / f"{vm_id}.json"


def qmp_path(lab_root: Path, vm_id: str) -> Path:
    # AF_UNIX paths are capped at 107 usable characters on Linux. Deep lab
    # directory trees can exceed that limit, so QMP sockets live in /tmp where
    # the path is guaranteed short. The socket is host-specific volatile state
    # (PLAN.md: "run/*.qmp — host-specific runtime files") so /tmp is correct.
    return Path("/tmp") / f"junior-{vm_id}.qmp"


def read_session(lab_root: Path, vm_id: str) -> dict | None:
    path = session_file(lab_root, vm_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        # A torn/corrupt host-specific run file is treated as no session;
        # reconcile() will clean it up. (Run files are rebuildable state.)
        return None


def cleanup_session(lab_root: Path, vm_id: str) -> None:
    for suffix in (".json", ".log"):
        (run_dir(lab_root) / f"{vm_id}{suffix}").unlink(missing_ok=True)
    qmp_path(lab_root, vm_id).unlink(missing_ok=True)


def _port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def allocate_vnc_display(used=(), start: int = 1, count: int = 64) -> int:
    """Return a VNC display N whose TCP port 5900+N is free on loopback and not
    already claimed by another session in `used`."""
    used = set(used)
    # Bind-test then release: a small TOCTOU window exists before QEMU binds the
    # port, so we also exclude displays already recorded in sibling run files.
    for display in range(start, start + count):
        if display in used:
            continue
        if _port_free(5900 + display):
            return display
    raise RuntimeError("no free VNC display in range")


def start_session(lab_root: Path, vm_id: str, spec: LaunchSpec,
                  runtime: Runtime) -> dict:
    run_dir(lab_root).mkdir(parents=True, exist_ok=True)
    used = set()
    for f in run_dir(lab_root).glob("*.json"):
        try:
            used.add(json.loads(f.read_text(encoding="utf-8"))["vnc_display"])
        except (json.JSONDecodeError, OSError, KeyError):
            pass
    display = allocate_vnc_display(used=used)
    spec = dataclasses.replace(
        spec, vnc_display=display,
        qmp_path=str(qmp_path(lab_root, vm_id).resolve()),
    )
    pid = runtime.launch(spec)
    data = {
        "vm_id": vm_id,
        "pid": pid,
        "marker": spec.name,
        "qmp": spec.qmp_path,
        "vnc_display": display,
        "vnc_port": 5900 + display,
        "disk": spec.disk,
    }
    session_file(lab_root, vm_id).write_text(json.dumps(data, indent=2) + "\n",
                                             encoding="utf-8")
    return data


def reconcile(lab_root: Path, vm_id: str, runtime: Runtime) -> RunStatus:
    s = read_session(lab_root, vm_id)
    if s is None:
        return RunStatus.STOPPED
    pid = s["pid"]
    if not runtime.process_alive(pid):
        cleanup_session(lab_root, vm_id)
        return RunStatus.STOPPED
    cmd = runtime.process_cmdline(pid)
    if not cmd or s["marker"] not in cmd:
        cleanup_session(lab_root, vm_id)
        return RunStatus.STOPPED
    return RunStatus.RUNNING


def is_running(lab_root: Path, vm_id: str, runtime: Runtime) -> bool:
    return reconcile(lab_root, vm_id, runtime) == RunStatus.RUNNING


def stop_session(lab_root: Path, vm_id: str, runtime: Runtime,
                 force: bool = False) -> None:
    s = read_session(lab_root, vm_id)
    if s is None:
        return
    if force:
        runtime.terminate(s["pid"], force=True)
        cleanup_session(lab_root, vm_id)
        return
    # Graceful: ask the guest to power down. The process lingers until the
    # guest shuts down; a later reconcile() cleans the run files once it exits.
    try:
        runtime.qmp_execute(Path(s["qmp"]), "system_powerdown")
    except Exception:
        pass
