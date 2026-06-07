"""Management VM domain service: persistent 'pet' VMs (DC, jump box, router,
mirror, tooling) on the project's isolated inner network, optionally with an
external NAT NIC. Lifecycle stopped<->running (running is reconciled). The
snapshot tree is implemented in M4b on top of this model.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import network, paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import Hardware, ManagementVM, QemuOpts
from .runtime import LaunchSpec, Runtime
from .slug import slugify

_MVM_MAC_BASE = 0x8000          # disjoint from slot MAC index range (0x0001+)


class MgmtError(Exception):
    pass


class MgmtNotFoundError(MgmtError):
    pass


class MgmtStateError(MgmtError):
    pass


class MgmtExistsError(MgmtError):
    pass


def _load(workspace_root: Path, slug: str) -> tuple[Path, Lab, list[ManagementVM]]:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    lab = read_lab(root)
    return root, lab, [ManagementVM.from_dict(d) for d in lab.management_vms]


def _save(root: Path, lab: Lab, mvms: list[ManagementVM]) -> None:
    lab.management_vms = [m.to_dict() for m in mvms]
    write_lab(root, lab)


def _find(mvms: list[ManagementVM], mvm_id: str) -> ManagementVM:
    for m in mvms:
        if m.id == mvm_id:
            return m
    raise MgmtNotFoundError(mvm_id)


def _emit(root: Path, slug: str, index: Index, mvm_id: str, operation: str,
          message: str, *, severity: str = "info", status: str = "ok",
          affected: list | None = None, now: str | None = None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity=severity, actor="operator",
        target_type="mvm", target_id=mvm_id, operation=operation, status=status,
        message=message, affected_artifacts=affected or [], preserved_artifacts=[],
        remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)


def _next_mac(slug: str, mvms: list[ManagementVM]) -> str:
    used = set()
    for m in mvms:
        parts = m.inner_nic_mac.split(":")
        used.add((int(parts[4], 16) << 8) | int(parts[5], 16))
    idx = _MVM_MAC_BASE
    while idx in used:
        idx += 1
    return network.slot_mac(slug, idx)


def create_mvm(workspace_root: Path, slug: str, name: str, index: Index,
               runtime: Runtime, *, install_iso: Path | None = None,
               disk_size_gb: int = 20, ram_mb: int = 1024, cpu: int = 1,
               external_nic: dict | None = None,
               now_iso: str | None = None) -> ManagementVM:
    root, lab, mvms = _load(workspace_root, slug)
    mname = slugify(name)
    if any(m.name == mname for m in mvms):
        raise MgmtExistsError(mname)

    active_rel = f"management/{mname}/active.qcow2"
    runtime.create_disk(root / active_rel, disk_size_gb)

    cd = None
    if install_iso is not None:
        install_iso = Path(install_iso)
        if not install_iso.exists():
            raise MgmtError(f"install ISO not found: {install_iso}")
        cd = f"isos/{install_iso.name}"
        (root / cd).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(install_iso, root / cd)

    mvm = ManagementVM(
        id=new_id("mvm"), name=mname, active_disk=active_rel, current_parent=None,
        hardware=Hardware(ram_mb=ram_mb, cpu=cpu), qemu=QemuOpts(),
        inner_nic_mac=_next_mac(lab.project.slug, mvms),
        external_nic=external_nic, cd=cd, snapshots=[],
    )
    mvms.append(mvm)
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm.id, "mvm.create",
          f"Created management VM {mname}", affected=[active_rel], now=now_iso)
    return mvm


def edit_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index, *,
             external_nic: dict | None = "__unset__", cd: str | None = "__unset__",
             hardware: dict | None = None, now_iso: str | None = None) -> ManagementVM:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if external_nic != "__unset__":
        m.external_nic = external_nic
    if cd != "__unset__":
        m.cd = cd
    if hardware is not None:
        m.hardware = Hardware.from_dict({**m.hardware.to_dict(), **hardware})
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.edit", f"Edited management VM {m.name}",
          now=now_iso)
    return m


def delete_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
               runtime: Runtime, now_iso: str | None = None) -> None:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before deleting")
    shutil.rmtree(root / "management" / m.name, ignore_errors=True)
    mvms = [x for x in mvms if x.id != mvm_id]
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.delete",
          f"Deleted management VM {m.name}", severity="warning",
          affected=[f"management/{m.name}"], now=now_iso)
