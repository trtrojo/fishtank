"""Slot domain service: a durable Windows identity (hostname, deterministic MAC,
answer media) bound to one golden, with a disposable overlay disk. Lifecycle
empty <-> deployed, on top of the manifest + events + index, through the Runtime
port and the answer_media generator.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import answer_media, network, paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import (
    DEPLOYED,
    EMPTY,
    READY,
    AnswerMedia,
    Deploy,
    Golden,
    Identity,
    LaunchConfig,
    Slot,
)
from .runtime import LaunchSpec, Runtime
from .slug import slugify


class SlotError(Exception):
    pass


class SlotNotFoundError(SlotError):
    pass


class SlotStateError(SlotError):
    pass


class SlotExistsError(SlotError):
    pass


def _load(workspace_root: Path, slug: str) -> tuple[Path, Lab, list[Slot]]:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    lab = read_lab(root)
    return root, lab, [Slot.from_dict(d) for d in lab.slots]


def _save(root: Path, lab: Lab, slot_list: list[Slot]) -> None:
    lab.slots = [s.to_dict() for s in slot_list]
    write_lab(root, lab)


def _find(slot_list: list[Slot], slot_id: str) -> Slot:
    for s in slot_list:
        if s.id == slot_id:
            return s
    raise SlotNotFoundError(slot_id)


def _golden(lab: Lab, golden_id: str) -> Golden:
    for d in lab.goldens:
        if d["id"] == golden_id:
            return Golden.from_dict(d)
    raise SlotError(f"golden {golden_id} not found")


def _emit(root: Path, slug: str, index: Index, slot_id: str, operation: str,
          message: str, *, severity: str = "info", status: str = "ok",
          affected: list | None = None, now: str | None = None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity=severity, actor="operator",
        target_type="slot", target_id=slot_id, operation=operation,
        status=status, message=message, affected_artifacts=affected or [],
        preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)


def _next_mac(slug: str, slot_list: list[Slot]) -> str:
    used = set()
    for s in slot_list:
        parts = s.identity.mac.split(":")
        used.add((int(parts[4], 16) << 8) | int(parts[5], 16))
    idx = 1
    while idx in used:
        idx += 1
    return network.slot_mac(slug, idx)


def create_slot(workspace_root: Path, slug: str, name: str, golden_id: str,
                index: Index, *, hostname: str, role: str | None = None,
                now_iso: str | None = None) -> Slot:
    root, lab, slot_list = _load(workspace_root, slug)
    sname = slugify(name)
    if any(s.name == sname for s in slot_list):
        raise SlotExistsError(sname)
    golden = _golden(lab, golden_id)        # raises SlotError if missing

    mac = _next_mac(lab.project.slug, slot_list)
    answer = None
    if golden.answer_template:              # seed the slot's own editable copy
        answer = AnswerMedia.from_dict(golden.answer_template)

    slot = Slot(
        id=new_id("slt"), name=sname, hostname=hostname, golden_id=golden_id,
        state=EMPTY,
        identity=Identity(mac=mac, role=role, answer_media=answer),
        launch_config=LaunchConfig(), deploy=None,
    )
    slot_list.append(slot)
    _save(root, lab, slot_list)
    _emit(root, slug, index, slot.id, "slot.create",
          f"Created slot {sname} (mac {mac})", now=now_iso)
    return slot


def edit_slot(workspace_root: Path, slug: str, slot_id: str, index: Index, *,
              hostname: str | None = None, role: str | None = None,
              launch_config: dict | None = None, answer_media: dict | None = None,
              now_iso: str | None = None) -> Slot:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if hostname is not None:
        s.hostname = hostname
    if role is not None:
        s.identity.role = role
    if launch_config is not None:
        s.launch_config = LaunchConfig.from_dict(
            {**s.launch_config.to_dict(), **launch_config})
    if answer_media is not None:
        s.identity.answer_media = AnswerMedia.from_dict(answer_media)
    _save(root, lab, slot_list)
    _emit(root, slug, index, slot_id, "slot.edit", f"Edited slot {s.name}",
          now=now_iso)
    return s


def delete_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
                runtime: Runtime, now_iso: str | None = None) -> None:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if sessions.is_running(root, slot_id, runtime):
        raise SlotStateError("stop the slot before deleting")
    shutil.rmtree(root / "slots" / s.name, ignore_errors=True)
    slot_list = [x for x in slot_list if x.id != slot_id]
    _save(root, lab, slot_list)
    _emit(root, slug, index, slot_id, "slot.delete",
          f"Deleted slot {s.name}", severity="warning",
          affected=[f"slots/{s.name}"], now=now_iso)


def _subst_vars(slot: Slot, project_slug: str, golden: Golden) -> dict:
    parts = slot.identity.mac.split(":")
    index = (int(parts[4], 16) << 8) | int(parts[5], 16)
    return {
        "hostname": slot.hostname, "mac": slot.identity.mac, "slot": slot.name,
        "index": index, "project": project_slug, "golden": golden.slug,
    }


def deploy_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
                runtime: Runtime, now_iso: str | None = None) -> Slot:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if s.state != EMPTY:
        raise SlotStateError("deploy is only valid from the empty state")
    if sessions.is_running(root, slot_id, runtime):
        raise SlotStateError("stop the slot before deploying")
    golden = _golden(lab, s.golden_id)
    if golden.state != READY or golden.disk is None:
        raise SlotStateError("the bound golden must be ready before deploy")

    overlay_rel = f"slots/{s.name}/overlay.qcow2"
    overlay_abs = root / overlay_rel
    backing_rel = os.path.relpath(root / golden.disk, overlay_abs.parent)
    runtime.create_overlay(overlay_abs, Path(backing_rel))

    answer_built = None
    if s.identity.answer_media is not None:
        am = s.identity.answer_media
        data = answer_media.build_media(am.files, am.mount_format,
                                        _subst_vars(s, lab.project.slug, golden))
        answer_built = f"slots/{s.name}/{answer_media.media_filename(am.mount_format)}"
        (root / answer_built).parent.mkdir(parents=True, exist_ok=True)
        (root / answer_built).write_bytes(data)

    s.state = DEPLOYED
    s.deploy = Deploy(overlay=overlay_rel, answer_built=answer_built,
                      first_boot_done=False)
    _save(root, lab, slot_list)
    affected = [overlay_rel] + ([answer_built] if answer_built else [])
    _emit(root, slug, index, slot_id, "slot.deploy",
          f"Deployed slot {s.name} from {golden.slug}", affected=affected,
          now=now_iso)
    return s


def undeploy_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> Slot:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if s.state != DEPLOYED:
        raise SlotStateError("undeploy is only valid from the deployed state")
    if sessions.is_running(root, slot_id, runtime):
        raise SlotStateError("stop the slot before undeploying")
    shutil.rmtree(root / "slots" / s.name, ignore_errors=True)
    s.state = EMPTY
    s.deploy = None
    _save(root, lab, slot_list)
    _emit(root, slug, index, slot_id, "slot.undeploy",
          f"Undeployed slot {s.name} (identity preserved)", severity="warning",
          affected=[f"slots/{s.name}"], now=now_iso)
    return s


def _launch_spec(root: Path, slug: str, s: Slot, golden: Golden) -> LaunchSpec:
    lc = s.launch_config
    ram = lc.ram_mb if lc.ram_mb is not None else golden.hardware.ram_mb
    cpu = lc.cpu if lc.cpu is not None else golden.hardware.cpu
    # NOTE: LaunchConfig.display is intentionally not applied yet — build_qemu_argv
    # hard-codes "-vga std"; honoring a per-slot display is deferred to a later milestone.
    floppy = None
    cds = []
    if s.deploy and s.deploy.answer_built:
        built = str((root / s.deploy.answer_built).resolve())
        if s.deploy.answer_built.endswith(".img"):
            floppy = built
        else:
            cds.append({"file": built, "id": "answercd"})
    if lc.cd:
        cds.append({"file": str((root / lc.cd).resolve()), "id": "launchcd"})
    return LaunchSpec(
        name=f"junior:{s.id}",
        disk=str((root / s.deploy.overlay).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=golden.qemu.disk_bus, nic_model=golden.qemu.nic_model,
        ram_mb=ram, cpu=cpu,
        mac=s.identity.mac,
        inner_mcast=network.mcast_address(slug), inner_port=network.mcast_port(slug),
        floppy=floppy, cds=cds, extra_args=list(golden.qemu.extra_args),
    )


def start_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
               runtime: Runtime, now_iso: str | None = None) -> dict:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if s.state != DEPLOYED or s.deploy is None:
        raise SlotStateError("slot must be deployed before start")
    existing = sessions.read_session(root, slot_id)
    if existing and sessions.is_running(root, slot_id, runtime):
        return existing
    golden = _golden(lab, s.golden_id)
    spec = _launch_spec(root, lab.project.slug, s, golden)
    session = sessions.start_session(root, slot_id, spec, runtime)
    if not s.deploy.first_boot_done:
        s.deploy.first_boot_done = True
        _save(root, lab, slot_list)
    _emit(root, slug, index, slot_id, "slot.start",
          f"Started slot {s.name} (VNC 127.0.0.1:{session['vnc_port']})",
          now=now_iso)
    return session


def stop_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
              runtime: Runtime, force: bool = False,
              now_iso: str | None = None) -> None:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    sessions.stop_session(root, slot_id, runtime, force=force)
    _emit(root, slug, index, slot_id, "slot.stop",
          f"Stopped slot {s.name} (force={force})",
          severity="warning" if force else "info", now=now_iso)


def slot_status(workspace_root: Path, slug: str, slot_id: str,
                runtime: Runtime) -> dict:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    running = sessions.is_running(root, slot_id, runtime)
    session = sessions.read_session(root, slot_id) if running else None
    return {**s.to_dict(), "running": running, "session": session}


def reset_slot(workspace_root: Path, slug: str, slot_id: str, index: Index,
               runtime: Runtime, now_iso: str | None = None) -> Slot:
    root, lab, slot_list = _load(workspace_root, slug)
    s = _find(slot_list, slot_id)
    if s.state != DEPLOYED or s.deploy is None:
        raise SlotStateError("only a deployed slot can be reset")
    if sessions.is_running(root, slot_id, runtime):
        raise SlotStateError("stop the slot before resetting")
    golden = _golden(lab, s.golden_id)
    overlay_abs = root / s.deploy.overlay
    overlay_abs.unlink(missing_ok=True)
    backing_rel = os.path.relpath(root / golden.disk, overlay_abs.parent)
    runtime.create_overlay(overlay_abs, Path(backing_rel))
    if s.identity.answer_media is not None and s.deploy.answer_built:
        am = s.identity.answer_media
        data = answer_media.build_media(am.files, am.mount_format,
                                        _subst_vars(s, lab.project.slug, golden))
        (root / s.deploy.answer_built).parent.mkdir(parents=True, exist_ok=True)
        (root / s.deploy.answer_built).write_bytes(data)
    s.deploy.first_boot_done = False
    _save(root, lab, slot_list)
    _emit(root, slug, index, slot_id, "slot.reset",
          f"Reset slot {s.name} (disk rebuilt, identity preserved)",
          severity="warning", affected=[s.deploy.overlay], now=now_iso)
    return s


def reconcile_all(workspace_root: Path, runtime: Runtime) -> None:
    """Reconcile every slot's runtime session across all labs (startup sweep)."""
    projects_dir = Path(workspace_root) / "projects"
    if not projects_dir.exists():
        return
    for lab_json in sorted(projects_dir.glob("*/lab.json")):
        root = lab_json.parent
        lab = read_lab(root)
        for d in lab.slots:
            sessions.reconcile(root, d["id"], runtime)
