"""Slot domain service: a durable Windows identity (hostname, deterministic MAC,
answer media) bound to one golden, with a disposable overlay disk. Lifecycle
empty <-> deployed, on top of the manifest + events + index, through the Runtime
port and the answer_media generator.
"""

from __future__ import annotations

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
