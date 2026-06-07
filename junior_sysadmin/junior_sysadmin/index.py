"""Global SQLite index — a derived, rebuildable cache over per-lab manifests and
event logs. It is never the source of truth: rebuild() repopulates it entirely by
scanning workspace/projects/*/lab.json + events.jsonl.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .events import Event, read_events
from .manifest import read_lab

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    mcast_address TEXT NOT NULL,
    mac_prefix TEXT NOT NULL,
    created_at TEXT NOT NULL,
    rel_path TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    project_slug TEXT,
    correlation_id TEXT,
    timestamp TEXT,
    severity TEXT,
    actor TEXT,
    target_type TEXT,
    target_id TEXT,
    operation TEXT,
    status TEXT,
    message TEXT
);
"""


class Index:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()

    @classmethod
    def open(cls, db_path: Path) -> "Index":
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.executescript(_SCHEMA)
        conn.commit()
        return cls(conn)

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def upsert_project(self, slug: str, name: str, mcast_address: str,
                       mac_prefix: str, created_at: str, rel_path: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO projects "
                "(slug, name, mcast_address, mac_prefix, created_at, rel_path) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (slug, name, mcast_address, mac_prefix, created_at, rel_path),
            )
            self.conn.commit()

    def delete_project(self, slug: str) -> None:
        with self._lock:
            self.conn.execute("DELETE FROM projects WHERE slug = ?", (slug,))
            self.conn.commit()

    def list_projects(self) -> list[dict]:
        with self._lock:
            cur = self.conn.execute("SELECT * FROM projects ORDER BY created_at, slug")
            return [dict(r) for r in cur.fetchall()]

    def _insert_event(self, project_slug: str, ev: Event) -> None:
        # Index stores a queryable subset of event fields; the full event
        # (incl. affected/preserved_artifacts, remediation) lives in events.jsonl.
        self.conn.execute(
            "INSERT OR IGNORE INTO events "
            "(id, project_slug, correlation_id, timestamp, severity, actor, "
            " target_type, target_id, operation, status, message) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ev.id, project_slug, ev.correlation_id, ev.timestamp, ev.severity,
             ev.actor, ev.target_type, ev.target_id, ev.operation, ev.status,
             ev.message),
        )

    def ingest_event(self, project_slug: str, event: Event) -> None:
        with self._lock:
            self._insert_event(project_slug, event)
            self.conn.commit()

    def list_events(self, project_slug: str | None = None) -> list[dict]:
        with self._lock:
            if project_slug is None:
                cur = self.conn.execute(
                    "SELECT * FROM events ORDER BY timestamp, id")
            else:
                cur = self.conn.execute(
                    "SELECT * FROM events WHERE project_slug = ? ORDER BY timestamp, id",
                    (project_slug,))
            return [dict(r) for r in cur.fetchall()]

    def rebuild(self, workspace_root: Path) -> None:
        projects_dir = Path(workspace_root) / "projects"
        with self._lock:
            with self.conn:  # one transaction: commit on success, rollback on error
                self.conn.execute("DELETE FROM projects")
                self.conn.execute("DELETE FROM events")
                if projects_dir.exists():
                    for lab_json in sorted(projects_dir.glob("*/lab.json")):
                        root = lab_json.parent
                        lab = read_lab(root)
                        p = lab.project
                        self.conn.execute(
                            "INSERT OR REPLACE INTO projects "
                            "(slug, name, mcast_address, mac_prefix, created_at, rel_path) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (p.slug, p.name, p.network.mcast_address,
                             p.network.mac_prefix, p.created_at, f"projects/{root.name}"),
                        )
                        for ev in read_events(root):
                            self._insert_event(p.slug, ev)
