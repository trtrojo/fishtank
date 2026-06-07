"""Management VM domain service: persistent 'pet' VMs (DC, jump box, router,
mirror, tooling) on the project's isolated inner network, optionally with an
external NAT NIC. Lifecycle stopped<->running (running is reconciled). The
snapshot tree is implemented in M4b on top of this model.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import network, paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import Hardware, ManagementVM, QemuOpts, Snapshot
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


def _launch_spec(root: Path, slug: str, m: ManagementVM) -> LaunchSpec:
    ext = "user" if (m.external_nic and m.external_nic.get("mode") == "user") else None
    cd = str((root / m.cd).resolve()) if m.cd else None
    return LaunchSpec(
        name=f"junior:{m.id}",
        disk=str((root / m.active_disk).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=m.qemu.disk_bus, nic_model=m.qemu.nic_model,
        ram_mb=m.hardware.ram_mb, cpu=m.hardware.cpu,
        cd_iso=cd, cd_boot=cd is not None, mac=m.inner_nic_mac,
        inner_mcast=network.mcast_address(slug), inner_port=network.mcast_port(slug),
        external_nic=ext, extra_args=list(m.qemu.extra_args),
    )


def start_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
              runtime: Runtime, now_iso: str | None = None) -> dict:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    existing = sessions.read_session(root, mvm_id)
    if existing and sessions.is_running(root, mvm_id, runtime):
        return existing
    spec = _launch_spec(root, lab.project.slug, m)
    session = sessions.start_session(root, mvm_id, spec, runtime)
    _emit(root, slug, index, mvm_id, "mvm.start",
          f"Started management VM {m.name} (VNC 127.0.0.1:{session['vnc_port']})",
          now=now_iso)
    return session


def stop_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
             runtime: Runtime, force: bool = False,
             now_iso: str | None = None) -> None:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    sessions.stop_session(root, mvm_id, runtime, force=force)   # never deletes the disk
    _emit(root, slug, index, mvm_id, "mvm.stop",
          f"Stopped management VM {m.name} (force={force})",
          severity="warning" if force else "info", now=now_iso)


def mvm_status(workspace_root: Path, slug: str, mvm_id: str,
               runtime: Runtime) -> dict:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    running = sessions.is_running(root, mvm_id, runtime)
    session = sessions.read_session(root, mvm_id) if running else None
    return {**m.to_dict(), "running": running, "session": session}


def reconcile_all(workspace_root: Path, runtime: Runtime) -> None:
    """Reconcile every management VM's runtime session across all labs."""
    projects_dir = Path(workspace_root) / "projects"
    if not projects_dir.exists():
        return
    for lab_json in sorted(projects_dir.glob("*/lab.json")):
        root = lab_json.parent
        lab = read_lab(root)
        for d in lab.management_vms:
            sessions.reconcile(root, d["id"], runtime)


def _find_snapshot(m: ManagementVM, snapshot_id: str) -> Snapshot:
    for s in m.snapshots:
        if s.id == snapshot_id:
            return s
    raise MgmtNotFoundError(snapshot_id)


def snapshot_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                 runtime: Runtime, *, label: str, description: str = "",
                 now_iso: str | None = None) -> Snapshot:
    """Freeze the current writable disk into a read-only snapshot and start a
    fresh writable overlay on top of it. Requires the VM stopped."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before taking a snapshot")
    snap_id = new_id("snp")
    snap_rel = f"management/{m.name}/{snap_id}.qcow2"
    active_abs = root / m.active_disk
    os.replace(active_abs, root / snap_rel)                 # freeze current leaf
    backing_rel = os.path.relpath(root / snap_rel, active_abs.parent)
    runtime.create_overlay(active_abs, Path(backing_rel))   # fresh writable leaf
    snap = Snapshot(id=snap_id, label=label, description=description,
                    disk=snap_rel, parent=m.current_parent, protected=False,
                    created_at=now_iso or utcnow_iso())
    m.snapshots.append(snap)
    m.current_parent = snap_id
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot",
          f"Snapshot '{label}' of {m.name}", affected=[snap_rel], now=now_iso)
    return snap


def restore_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                runtime: Runtime, snapshot_id: str,
                now_iso: str | None = None) -> ManagementVM:
    """Discard the current writable overlay and re-create it over `snapshot_id`,
    branching the tree. Requires the VM stopped."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before restoring")
    active_abs = root / m.active_disk
    active_abs.unlink(missing_ok=True)
    backing_rel = os.path.relpath(root / s.disk, active_abs.parent)
    runtime.create_overlay(active_abs, Path(backing_rel))
    m.current_parent = snapshot_id
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.restore",
          f"Restored {m.name} to snapshot '{s.label}'",
          severity="warning", affected=[m.active_disk], now=now_iso)
    return m


def delete_snapshot(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                    snapshot_id: str, now_iso: str | None = None) -> None:
    """Delete a snapshot only when nothing depends on it: no child snapshot, not
    the current active's parent, and not protected. Those guarantee the snapshot
    is absent from the active backing chain, so removing its file is safe."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    if s.protected:
        raise MgmtStateError("snapshot is protected")
    if any(o.parent == snapshot_id for o in m.snapshots) or m.current_parent == snapshot_id:
        raise MgmtStateError("snapshot has children; delete leaves only")
    (root / s.disk).unlink(missing_ok=True)
    m.snapshots = [o for o in m.snapshots if o.id != snapshot_id]
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot.delete",
          f"Deleted snapshot '{s.label}' of {m.name}",
          severity="warning", affected=[s.disk], now=now_iso)


def set_snapshot_protected(workspace_root: Path, slug: str, mvm_id: str,
                           index: Index, snapshot_id: str, protected: bool,
                           now_iso: str | None = None) -> Snapshot:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    s.protected = protected
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot.protect",
          f"{'Protected' if protected else 'Unprotected'} snapshot '{s.label}'",
          now=now_iso)
    return s
