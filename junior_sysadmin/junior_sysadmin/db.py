"""SQLite storage for Junior Sysadmin."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    workspace_path TEXT NOT NULL,
    network_mode TEXT NOT NULL DEFAULT 'socket-mcast',
    mcast_address TEXT NOT NULL,
    local_bind_address TEXT NOT NULL DEFAULT '127.0.0.1',
    mac_prefix TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS golden_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'draft',
    lock_state TEXT NOT NULL DEFAULT 'editable',
    finalized_disk_path TEXT,
    ram_mb INTEGER NOT NULL DEFAULT 512,
    cpu_count INTEGER NOT NULL DEFAULT 1,
    qemu_binary TEXT NOT NULL DEFAULT 'qemu-system-x86_64',
    extra_qemu_args TEXT NOT NULL DEFAULT '[]',
    display_width INTEGER NOT NULL DEFAULT 1024,
    display_height INTEGER NOT NULL DEFAULT 768,
    identity_media_template_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(project_id, slug)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    actor TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id INTEGER,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL,
    affected_artifacts TEXT NOT NULL DEFAULT '[]',
    preserved_artifacts TEXT NOT NULL DEFAULT '[]',
    remediation TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return dict(row)
