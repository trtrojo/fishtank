"""Golden image domain service: the draft -> finalizing -> ready lifecycle on
top of the M0 manifest (source of truth) + events + index, driven through the
Runtime port. Goldens are parsed into Golden dataclasses at this boundary;
slots/management_vms stay raw in the manifest.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import DRAFT, FINALIZING, READY, Builder, Golden, Hardware, QemuOpts
from .runtime import LaunchSpec, Runtime
from .slug import slugify


class GoldenError(Exception):
    pass


class GoldenNotFoundError(GoldenError):
    pass


class GoldenStateError(GoldenError):
    pass


def _load(workspace_root: Path, slug: str) -> tuple[Path, Lab, list[Golden]]:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    lab = read_lab(root)
    return root, lab, [Golden.from_dict(d) for d in lab.goldens]


def _save(root: Path, lab: Lab, goldens: list[Golden]) -> None:
    lab.goldens = [g.to_dict() for g in goldens]
    write_lab(root, lab)


def _find(goldens: list[Golden], golden_id: str) -> Golden:
    for g in goldens:
        if g.id == golden_id:
            return g
    raise GoldenNotFoundError(golden_id)


def _emit(root: Path, slug: str, index: Index, golden_id: str, operation: str,
          message: str, *, severity: str = "info", status: str = "ok",
          affected: list | None = None, now: str | None = None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity=severity, actor="operator",
        target_type="golden", target_id=golden_id, operation=operation,
        status=status, message=message, affected_artifacts=affected or [],
        preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)


def create_golden(workspace_root: Path, slug: str, name: str,
                  install_iso_source: Path, disk_size_gb: int, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> Golden:
    root, lab, goldens = _load(workspace_root, slug)
    install_iso_source = Path(install_iso_source)
    if not install_iso_source.exists():
        raise GoldenError(f"install ISO not found: {install_iso_source}")

    gid = new_id("gld")
    build_id = new_id("bld")
    gslug = slugify(name)

    iso_rel = f"isos/{install_iso_source.name}"
    iso_dst = root / iso_rel
    iso_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(install_iso_source, iso_dst)

    builder_rel = f"builds/{build_id}/disk.qcow2"
    runtime.create_disk(root / builder_rel, disk_size_gb)

    golden = Golden(
        id=gid, name=name, slug=gslug, state=DRAFT, generalized=False,
        disk=None, hardware=Hardware(), qemu=QemuOpts(), answer_template=None,
        builder=Builder(build_id=build_id, disk=builder_rel,
                        install_iso=iso_rel, nat=False),
    )
    goldens.append(golden)
    _save(root, lab, goldens)
    _emit(root, slug, index, gid, "golden.create",
          f"Created golden {gslug}", affected=[builder_rel, iso_rel],
          now=now_iso)
    return golden
