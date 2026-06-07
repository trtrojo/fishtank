"""Generic per-VM power channel (QMP + process), kind-agnostic.

Operates on any running VM's runtime session (run file) by vm_id:
shutdown/reboot/pause/resume via QMP, force-off via process terminate, and
Ctrl+Alt+Del via QMP send-key. 'start' is kind-specific (golden builder vs slot)
and lives in those services, not here.
"""

from __future__ import annotations

from pathlib import Path

from . import sessions
from .runtime import Runtime


class PowerError(Exception):
    pass


class PowerNotRunningError(PowerError):
    pass


_QMP = {
    "shutdown": "system_powerdown",
    "reboot": "system_reset",
    "pause": "stop",
    "resume": "cont",
}
ACTIONS = ("shutdown", "reboot", "pause", "resume", "off", "cad")

_CAD_KEYS = [
    {"type": "qcode", "data": "ctrl"},
    {"type": "qcode", "data": "alt"},
    {"type": "qcode", "data": "delete"},
]


def power_action(lab_root: Path, vm_id: str, runtime: Runtime,
                 action: str) -> None:
    """Apply a power action to a running VM. Raises PowerError on an unknown
    action, PowerNotRunningError if the VM isn't running."""
    if action not in ACTIONS:
        raise PowerError(f"unknown power action {action!r}")
    if not sessions.is_running(lab_root, vm_id, runtime):
        raise PowerNotRunningError(vm_id)
    s = sessions.read_session(lab_root, vm_id)
    if s is None:
        raise PowerNotRunningError(vm_id)

    if action == "off":
        runtime.terminate(s["pid"], force=True)
        sessions.cleanup_session(lab_root, vm_id)
        return
    qmp = Path(s["qmp"])
    if action == "cad":
        runtime.qmp_execute(qmp, "send-key", {"keys": _CAD_KEYS})
        return
    runtime.qmp_execute(qmp, _QMP[action])
