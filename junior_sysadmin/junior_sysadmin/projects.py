"""Project (lab) CRUD. The lab directory + lab.json is the source of truth; the
index is updated as a derived cache. Network params are derived deterministically
from the slug so they are portable.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import paths
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import (
    SCHEMA_VERSION,
    Lab,
    Network,
    Project,
    read_lab,
    write_lab,
)
from .network import mac_prefix, mcast_address
from .slug import slugify


class ProjectExistsError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


def create_project(workspace_root: Path, name: str, index: Index,
                   now_iso: str | None = None) -> Lab:
    slug = slugify(name)
    root = paths.lab_root(workspace_root, slug)
    if (root / "lab.json").exists():
        raise ProjectExistsError(slug)
    now = now_iso or utcnow_iso()

    network = Network(
        mode="socket-mcast",
        mcast_address=mcast_address(slug),
        bind_address="127.0.0.1",
        mac_prefix=mac_prefix(slug),
    )
    lab = Lab(
        schema_version=SCHEMA_VERSION,
        project=Project(name=name, slug=slug, network=network, created_at=now),
    )

    root.mkdir(parents=True, exist_ok=True)
    write_lab(root, lab)

    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"), timestamp=now,
        severity="info", actor="operator", target_type="project", target_id=slug,
        operation="project.create", status="ok",
        message=f"Created project {slug}",
        affected_artifacts=["lab.json"], preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)

    index.upsert_project(slug, name, network.mcast_address, network.mac_prefix,
                         now, f"projects/{slug}")
    index.ingest_event(slug, event)
    return lab


def list_projects(index: Index) -> list[dict]:
    return index.list_projects()


def get_project(workspace_root: Path, slug: str) -> Lab:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        raise ProjectNotFoundError(slug)
    return read_lab(root)


def delete_project(workspace_root: Path, slug: str, index: Index,
                   now_iso: str | None = None) -> None:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        raise ProjectNotFoundError(slug)
    now = now_iso or utcnow_iso()
    # Record the destructive op in the index before the lab dir (and its
    # per-lab log) is removed. NOTE (M0): deleting a project removes its
    # directory and its event history with it (the portable lab-folder model:
    # deleting the folder is the delete). This delete event is therefore a
    # within-session convenience only -- it has no surviving source, so a
    # later index.rebuild() (e.g. on next startup) drops it. Durable
    # cross-lab lifecycle auditing is deferred past M0.
    index.ingest_event(slug, Event(
        id=new_id("evt"), correlation_id=new_id("cor"), timestamp=now,
        severity="warning", actor="operator", target_type="project",
        target_id=slug, operation="project.delete", status="ok",
        message=f"Deleted project {slug}",
        affected_artifacts=[f"projects/{slug}"], preserved_artifacts=[],
        remediation=None,
    ))
    shutil.rmtree(root)
    index.delete_project(slug)
