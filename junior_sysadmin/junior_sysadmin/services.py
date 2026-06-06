"""Domain services for the first Junior Sysadmin implementation slice."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from .db import row_to_dict
from .slug import slugify


PROJECT_DIRS = (
    "goldens",
    "builds",
    "overlays",
    "management",
    "identity",
    "run",
    "isos",
)


class ValidationError(ValueError):
    """Raised when user input fails domain validation."""


class NotFoundError(LookupError):
    """Raised when a requested resource does not exist."""


def _unique_slug(conn: sqlite3.Connection, table: str, base: str, project_id: int | None = None) -> str:
    slug = slugify(base)
    candidate = slug
    suffix = 2
    while True:
        if project_id is None:
            row = conn.execute(f"SELECT id FROM {table} WHERE slug = ?", (candidate,)).fetchone()
        else:
            row = conn.execute(
                f"SELECT id FROM {table} WHERE project_id = ? AND slug = ?",
                (project_id, candidate),
            ).fetchone()
        if row is None:
            return candidate
        candidate = f"{slug}-{suffix}"
        suffix += 1


def _network_values(slug: str) -> tuple[str, str]:
    digest = hashlib.sha256(slug.encode("utf-8")).digest()
    mcast = f"239.{digest[0]}.{digest[1]}.{digest[2]}"
    mac_prefix = f"52:54:{digest[0]:02x}:{digest[1]:02x}"
    return mcast, mac_prefix


def _project_workspace(root: Path, slug: str) -> Path:
    return root / "projects" / slug


def create_event(
    conn: sqlite3.Connection,
    *,
    operation: str,
    status: str,
    message: str,
    target_type: str,
    target_id: int | None = None,
    project_id: int | None = None,
    severity: str = "info",
    actor: str = "local-operator",
    affected_artifacts: list[str] | None = None,
    preserved_artifacts: list[str] | None = None,
    remediation: str | None = None,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    correlation_id = correlation_id or str(uuid.uuid4())
    conn.execute(
        """
        INSERT INTO events (
            correlation_id, severity, actor, target_type, target_id, project_id,
            operation, status, message, affected_artifacts, preserved_artifacts,
            remediation
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            correlation_id,
            severity,
            actor,
            target_type,
            target_id,
            project_id,
            operation,
            status,
            message,
            json.dumps(affected_artifacts or []),
            json.dumps(preserved_artifacts or []),
            remediation,
        ),
    )
    row = conn.execute("SELECT * FROM events WHERE id = last_insert_rowid()").fetchone()
    return _decode_event(dict(row))


def create_project(conn: sqlite3.Connection, *, name: str, workspace_root: Path) -> dict[str, Any]:
    name = name.strip()
    if not name:
        raise ValidationError("Project name is required.")

    slug = _unique_slug(conn, "projects", name)
    mcast, mac_prefix = _network_values(slug)
    workspace_path = _project_workspace(workspace_root, slug)

    for dirname in PROJECT_DIRS:
        (workspace_path / dirname).mkdir(parents=True, exist_ok=True)

    conn.execute(
        """
        INSERT INTO projects (
            name, slug, workspace_path, network_mode, mcast_address,
            local_bind_address, mac_prefix, state
        ) VALUES (?, ?, ?, 'socket-mcast', ?, '127.0.0.1', ?, 'active')
        """,
        (name, slug, str(workspace_path), mcast, mac_prefix),
    )
    project_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    create_event(
        conn,
        operation="project.create",
        status="succeeded",
        message=f"Created project {name}.",
        target_type="project",
        target_id=project_id,
        project_id=project_id,
        affected_artifacts=[str(workspace_path)],
    )
    conn.commit()
    return get_project(conn, project_id)


def list_projects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC, id DESC").fetchall()
    return [dict(row) for row in rows]


def get_project(conn: sqlite3.Connection, project_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    project = row_to_dict(row)
    if project is None:
        raise NotFoundError(f"Project {project_id} not found.")
    return project


def create_golden_profile(
    conn: sqlite3.Connection,
    *,
    project_id: int,
    name: str,
    ram_mb: int = 512,
    cpu_count: int = 1,
) -> dict[str, Any]:
    name = name.strip()
    if not name:
        raise ValidationError("Golden Profile name is required.")
    if ram_mb < 128:
        raise ValidationError("RAM must be at least 128 MB.")
    if cpu_count < 1:
        raise ValidationError("CPU count must be at least 1.")

    project = get_project(conn, project_id)
    slug = _unique_slug(conn, "golden_profiles", name, project_id)
    conn.execute(
        """
        INSERT INTO golden_profiles (
            project_id, name, slug, state, lock_state, ram_mb, cpu_count
        ) VALUES (?, ?, ?, 'draft', 'editable', ?, ?)
        """,
        (project_id, name, slug, ram_mb, cpu_count),
    )
    profile_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    create_event(
        conn,
        operation="golden_profile.create",
        status="succeeded",
        message=f"Created draft Golden Profile {name}.",
        target_type="golden_profile",
        target_id=profile_id,
        project_id=project_id,
        affected_artifacts=[str(Path(project["workspace_path"]) / "goldens")],
    )
    conn.commit()
    return get_golden_profile(conn, profile_id)


def list_golden_profiles(conn: sqlite3.Connection, project_id: int) -> list[dict[str, Any]]:
    get_project(conn, project_id)
    rows = conn.execute(
        "SELECT * FROM golden_profiles WHERE project_id = ? ORDER BY created_at DESC, id DESC",
        (project_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def get_golden_profile(conn: sqlite3.Connection, profile_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM golden_profiles WHERE id = ?", (profile_id,)).fetchone()
    profile = row_to_dict(row)
    if profile is None:
        raise NotFoundError(f"Golden Profile {profile_id} not found.")
    return profile


def list_events(
    conn: sqlite3.Connection,
    *,
    project_id: int | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 500))
    if project_id is None:
        rows = conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM events WHERE project_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
            (project_id, limit),
        ).fetchall()
    return [_decode_event(dict(row)) for row in rows]


def _decode_event(event: dict[str, Any]) -> dict[str, Any]:
    event["affected_artifacts"] = json.loads(event.get("affected_artifacts") or "[]")
    event["preserved_artifacts"] = json.loads(event.get("preserved_artifacts") or "[]")
    return event
