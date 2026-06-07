"""Golden image domain service: the draft -> finalizing -> ready lifecycle on
top of the M0 manifest (source of truth) + events + index, driven through the
Runtime port. Goldens are parsed into Golden dataclasses at this boundary;
slots/management_vms stay raw in the manifest.
"""

from __future__ import annotations

import dataclasses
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


class GoldenExistsError(GoldenError):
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
    if any(g.slug == gslug for g in goldens):
        raise GoldenExistsError(gslug)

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


def start_builder(workspace_root: Path, slug: str, golden_id: str, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> dict:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if g.state != DRAFT or g.builder is None:
        raise GoldenStateError(f"golden {golden_id} is not a draft builder")
    existing = sessions.read_session(root, golden_id)
    if existing and sessions.is_running(root, golden_id, runtime):
        return existing

    cd = str((root / g.builder.install_iso).resolve()) if g.builder.install_iso else None
    spec = LaunchSpec(
        name=f"junior:{golden_id}",
        disk=str((root / g.builder.disk).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=g.qemu.disk_bus, nic_model=g.qemu.nic_model,
        ram_mb=g.hardware.ram_mb, cpu=g.hardware.cpu,
        cd_iso=cd, cd_boot=cd is not None, nat=g.builder.nat, extra_args=list(g.qemu.extra_args),
    )
    session = sessions.start_session(root, golden_id, spec, runtime)
    _emit(root, slug, index, golden_id, "golden.builder.start",
          f"Started builder for {g.slug} (VNC 127.0.0.1:{session['vnc_port']})",
          now=now_iso)
    return session


def stop_builder(workspace_root: Path, slug: str, golden_id: str, index: Index,
                 runtime: Runtime, force: bool = False,
                 now_iso: str | None = None) -> None:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    sessions.stop_session(root, golden_id, runtime, force=force)
    _emit(root, slug, index, golden_id, "golden.builder.stop",
          f"Stopped builder for {g.slug} (force={force})",
          severity="warning" if force else "info", now=now_iso)


def golden_status(workspace_root: Path, slug: str, golden_id: str,
                  runtime: Runtime) -> dict:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    running = sessions.is_running(root, golden_id, runtime)
    session = sessions.read_session(root, golden_id) if running else None
    return {**g.to_dict(), "running": running, "session": session}


def finalize(workspace_root: Path, slug: str, golden_id: str, index: Index,
             runtime: Runtime, confirm_generalized: bool,
             now_iso: str | None = None) -> Golden:
    if not confirm_generalized:
        raise GoldenStateError(
            "finalize requires confirmation the image is sysprepped/generalized")
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if g.state != DRAFT or g.builder is None:
        raise GoldenStateError(f"golden {golden_id} is not a draft to finalize")
    if sessions.is_running(root, golden_id, runtime):
        raise GoldenStateError("stop the builder before finalizing")

    builder_disk = root / g.builder.disk
    build_id = g.builder.build_id
    sealed_rel = f"goldens/{g.slug}.qcow2"
    sealed_abs = root / sealed_rel
    tmp_abs = sealed_abs.with_name(sealed_abs.name + ".tmp")

    # Persist FINALIZING before the seal so a crash is visible. If the process
    # is killed between here and the revert/replace below, the golden is left
    # stuck in FINALIZING with a possible .tmp; the startup reconcile sweep
    # (goldens.reconcile_all) recovers it back to draft.
    g.state = FINALIZING
    _save(root, lab, gs)
    try:
        runtime.seal(builder_disk, tmp_abs)
        os.replace(tmp_abs, sealed_abs)
    except BaseException:
        tmp_abs.unlink(missing_ok=True)
        g.state = DRAFT
        _save(root, lab, gs)
        _emit(root, slug, index, golden_id, "golden.finalize",
              f"Finalize failed for {g.slug}; reverted to draft",
              severity="error", status="error", now=now_iso)
        raise

    g.state = READY
    g.generalized = True
    g.disk = sealed_rel
    g.builder = None
    _save(root, lab, gs)
    shutil.rmtree(root / "builds" / build_id, ignore_errors=True)
    _emit(root, slug, index, golden_id, "golden.finalize",
          f"Sealed golden {g.slug}", affected=[sealed_rel], now=now_iso)
    return g


def delete_golden(workspace_root: Path, slug: str, golden_id: str, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> None:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if sessions.is_running(root, golden_id, runtime):
        raise GoldenStateError("stop the builder before deleting")
    if any(s.get("golden_id") == golden_id for s in lab.slots):
        raise GoldenStateError("golden has bound slots; delete them first")
    affected = []
    if g.builder is not None:
        shutil.rmtree(root / "builds" / g.builder.build_id, ignore_errors=True)
        affected.append(f"builds/{g.builder.build_id}")
    if g.disk is not None:
        (root / g.disk).unlink(missing_ok=True)
        affected.append(g.disk)
    gs = [x for x in gs if x.id != golden_id]
    _save(root, lab, gs)
    _emit(root, slug, index, golden_id, "golden.delete",
          f"Deleted golden {g.slug}", severity="warning", affected=affected,
          now=now_iso)


def clone_to_rebuild(workspace_root: Path, slug: str, golden_id: str,
                     new_name: str, index: Index, runtime: Runtime,
                     now_iso: str | None = None) -> Golden:
    root, lab, gs = _load(workspace_root, slug)
    src = _find(gs, golden_id)
    if src.state != READY or src.disk is None:
        raise GoldenStateError("can only clone a ready golden")

    new_slug = slugify(new_name)
    if any(x.slug == new_slug for x in gs):
        raise GoldenExistsError(new_slug)

    gid = new_id("gld")
    build_id = new_id("bld")
    builder_rel = f"builds/{build_id}/disk.qcow2"
    runtime.seal(root / src.disk, root / builder_rel)

    clone = Golden(
        id=gid, name=new_name, slug=new_slug, state=DRAFT,
        generalized=False, disk=None,
        hardware=dataclasses.replace(src.hardware),
        qemu=dataclasses.replace(src.qemu, extra_args=list(src.qemu.extra_args)),
        answer_template=src.answer_template,
        builder=Builder(build_id=build_id, disk=builder_rel,
                        install_iso=None, nat=False),
    )
    gs.append(clone)
    _save(root, lab, gs)
    _emit(root, slug, index, gid, "golden.clone",
          f"Cloned {src.slug} -> {clone.slug} for rebuild",
          affected=[builder_rel], now=now_iso)
    return clone


def reconcile_all(workspace_root: Path, runtime: Runtime, index: Index) -> None:
    """Startup sweep over every lab's goldens. Reconciles builder sessions
    (cleaning stale run files) and recovers goldens stuck in FINALIZING (process
    killed mid-seal): clean the partial .tmp and revert to draft so the operator
    can retry."""
    projects_dir = Path(workspace_root) / "projects"
    if not projects_dir.exists():
        return
    for lab_json in sorted(projects_dir.glob("*/lab.json")):
        root = lab_json.parent
        lab = read_lab(root)
        slug = lab.project.slug
        gs = [Golden.from_dict(d) for d in lab.goldens]
        changed = False
        for g in gs:
            sessions.reconcile(root, g.id, runtime)
            if g.state == FINALIZING:
                (root / f"goldens/{g.slug}.qcow2.tmp").unlink(missing_ok=True)
                g.state = DRAFT
                changed = True
                _emit(root, slug, index, g.id, "golden.finalize",
                      f"Recovered {g.slug} from interrupted finalize; reverted to draft",
                      severity="warning", status="error")
        if changed:
            _save(root, lab, gs)
