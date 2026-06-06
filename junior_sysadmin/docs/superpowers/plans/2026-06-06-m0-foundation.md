# M0 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the storage + API foundation for junior_sysadmin — a portable `lab.json` manifest per project, an append-only `events.jsonl`, a rebuildable global SQLite index, and a FastAPI app exposing project CRUD. No QEMU.

**Architecture:** The per-lab directory (`workspace/projects/<slug>/`) is the source of truth: `lab.json` (durable manifest) + `events.jsonl` (audit log). A global SQLite index is derived from those files purely for cross-lab listing and is fully rebuildable by scanning the workspace. All artifact paths are lab-relative; host-specific data (qemu binary, ports, bind address) is never persisted. Domain logic lives in small pure modules (network derivation, manifest (de)serialization, paths, events, index) that are unit-tested directly; the FastAPI layer is a thin wrapper tested with `TestClient`.

**Tech Stack:** Python 3.12, FastAPI + uvicorn, raw `sqlite3` (no ORM), `dataclasses` + `json`, pytest + httpx (`TestClient`). Frontend is vanilla HTML/JS/CSS, no build step.

---

## Spec references

This plan implements **M0 — Foundation** from `PLAN.md` (Build Roadmap):

> M0 — Foundation: FastAPI skeleton; `lab.json` read/write + relative-path resolution; SQLite index + rebuild; `events.jsonl`; project CRUD. No QEMU.

Supporting spec sections: *Lab Portability (V1 Design Constraints)*, *Project Networking* (deterministic mcast/MAC derivation), *Recovery and Events (lean)* (event fields, atomic temp-then-swap writes, confirmations), and *Manifest Schema (`lab.json`)*.

## File Structure (created in M0)

Flat package at `junior_sysadmin/` (matching the existing layout). Each module has one responsibility:

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/slug.py` | Slugify user names (kept from existing code). |
| `junior_sysadmin/clock.py` | UTC ISO-8601 timestamp helper (injectable for tests). |
| `junior_sysadmin/ids.py` | Opaque prefixed IDs (`evt_…`, `cor_…`). |
| `junior_sysadmin/network.py` | Deterministic per-slug mcast address + MAC prefix. |
| `junior_sysadmin/paths.py` | Lab-root resolution + relative/absolute path mapping with an inside-the-lab guard. |
| `junior_sysadmin/manifest.py` | `lab.json` dataclasses + atomic read/write (schema_version, round-trips future lists verbatim). |
| `junior_sysadmin/events.py` | `events.jsonl` append + read; Event dataclass + (de)serialization. |
| `junior_sysadmin/index.py` | Global SQLite index: upsert/list/delete projects, ingest/list events, full rebuild. |
| `junior_sysadmin/projects.py` | Project CRUD service wiring manifest + events + index + network. |
| `junior_sysadmin/config.py` | Runtime config (workspace root, db path, host, port). |
| `junior_sysadmin/app.py` | FastAPI app factory + project/event routes + static mount. |
| `junior_sysadmin/__main__.py` | uvicorn entrypoint. |
| `junior_sysadmin/static/{index.html,app.js,style.css}` | Minimal project UI. |
| `tests/test_*.py` | Unit + API tests (pytest). |

---

## Task 1: Clean slate + scaffolding

Delete the disposable prototype modules, keep `slug.py`, and set up `pyproject.toml`. The existing `junior_sysadmin/` package is a global-DB / absolute-path prototype that contradicts the design and is explicitly disposable.

**Files:**
- Delete: `junior_sysadmin/app.py`, `junior_sysadmin/db.py`, `junior_sysadmin/config.py`, `junior_sysadmin/services.py`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/index.html`, `junior_sysadmin/static/style.css`, `tests/test_app.py`, `tests/test_services.py`, `data/junior_sysadmin.db`
- Keep: `junior_sysadmin/slug.py`, `junior_sysadmin/__init__.py`, `junior_sysadmin/__main__.py` (will be overwritten in Task 11)
- Create: `pyproject.toml`, `tests/__init__.py`

- [ ] **Step 1: Remove disposable modules and stale artifacts**

```bash
git rm junior_sysadmin/app.py junior_sysadmin/db.py junior_sysadmin/config.py \
       junior_sysadmin/services.py junior_sysadmin/static/app.js \
       junior_sysadmin/static/index.html junior_sysadmin/static/style.css \
       tests/test_app.py tests/test_services.py
git rm --cached data/junior_sysadmin.db 2>/dev/null || true
rm -f data/junior_sysadmin.db
rm -rf junior_sysadmin/__pycache__ tests/__pycache__
```

- [ ] **Step 2: Create `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "junior_sysadmin"
version = "0.1.0"
description = "Local web-based manager for isolated Windows VM labs"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "httpx>=0.27",
]

# Flat layout: ship only the app package (not tests/docs). Without this,
# setuptools auto-discovery errors on multiple top-level packages.
[tool.setuptools]
packages = ["junior_sysadmin"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

- [ ] **Step 3: Create empty `tests/__init__.py`**

```python
```

(Empty file — makes `tests` an importable package.)

- [ ] **Step 4: Install dependencies (USER ACTION)**

Dependency installation is user-driven — do not run it automatically. Ask the user to run, in their environment:

```bash
pip install -e ".[dev]"
```

Expected: `fastapi`, `uvicorn`, `pytest`, `httpx` become importable. Verify after they confirm:

Run: `python -c "import fastapi, uvicorn, pytest, httpx; print('ok')"`
Expected: `ok`

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "chore: clear disposable prototype, add pyproject for M0 foundation

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: Deterministic network derivation

Per *Project Networking*: the mcast address and MAC prefix are derived deterministically from the project slug so they are portable (survive relocation, identical on any host). Tests assert format + determinism (not magic constants) so they stay correct without hand-computing SHA-256.

**Files:**
- Create: `junior_sysadmin/network.py`
- Test: `tests/test_network.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_network.py
import re

from junior_sysadmin.network import mac_prefix, mcast_address


def test_mac_prefix_format_and_determinism():
    a = mac_prefix("corp-lab")
    assert re.fullmatch(r"52:54:[0-9a-f]{2}:[0-9a-f]{2}", a)
    assert mac_prefix("corp-lab") == a  # deterministic


def test_mcast_address_format_and_determinism():
    a = mcast_address("corp-lab")
    assert re.fullmatch(r"239\.\d{1,3}\.\d{1,3}\.\d{1,3}", a)
    octets = [int(x) for x in a.split(".")]
    assert all(0 <= o <= 255 for o in octets)
    assert mcast_address("corp-lab") == a  # deterministic


def test_distinct_slugs_differ():
    assert mac_prefix("corp-lab") != mac_prefix("home-lab")
    assert mcast_address("corp-lab") != mcast_address("home-lab")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_network.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.network'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/network.py
"""Deterministic, portable per-project network parameters derived from the slug.

mcast address and MAC prefix must be reproducible on any host so a relocated lab
keeps the same isolated segment identity. We use SHA-256 (not the salted built-in
hash()) so results are stable across processes and machines.
"""

from __future__ import annotations

import hashlib

# QEMU locally-administered base; last two octets are slug-derived.
_MAC_BASE = "52:54"


def _digest(slug: str) -> bytes:
    return hashlib.sha256(slug.encode("utf-8")).digest()


def mac_prefix(slug: str) -> str:
    """4-octet MAC prefix, e.g. '52:54:0c:22'. Slots append 2 more octets."""
    d = _digest(slug)
    return f"{_MAC_BASE}:{d[0]:02x}:{d[1]:02x}"


def mcast_address(slug: str) -> str:
    """Admin-scoped multicast address in 239.0.0.0/8, e.g. '239.12.34.56'."""
    d = _digest(slug)
    return f"239.{d[2]}.{d[3]}.{d[4]}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_network.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/network.py tests/test_network.py
git commit -m "feat: deterministic per-slug mcast address and MAC prefix

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Clock and ID helpers

Tiny shared utilities: a UTC ISO-8601 timestamp and opaque prefixed IDs (the manifest uses opaque string IDs; events need unique ids + correlation ids).

**Files:**
- Create: `junior_sysadmin/clock.py`, `junior_sysadmin/ids.py`
- Test: `tests/test_clock.py`, `tests/test_ids.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_clock.py
from datetime import datetime

from junior_sysadmin.clock import utcnow_iso


def test_utcnow_iso_is_zulu_and_parseable():
    s = utcnow_iso()
    assert s.endswith("Z")
    # Parseable as ISO-8601 once Z is normalized to +00:00
    datetime.fromisoformat(s.replace("Z", "+00:00"))
```

```python
# tests/test_ids.py
from junior_sysadmin.ids import new_id


def test_new_id_prefix_and_uniqueness():
    a = new_id("evt")
    b = new_id("evt")
    assert a.startswith("evt_")
    assert a != b
    assert len(a) == len("evt_") + 8
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_clock.py tests/test_ids.py -v`
Expected: FAIL — `ModuleNotFoundError` for `junior_sysadmin.clock` / `junior_sysadmin.ids`

- [ ] **Step 3: Write minimal implementations**

```python
# junior_sysadmin/clock.py
"""UTC timestamp helper. Centralized so flows can inject a fixed time in tests."""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow_iso() -> str:
    """Current UTC time as ISO-8601 with a trailing 'Z', second precision."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
```

```python
# junior_sysadmin/ids.py
"""Opaque, prefixed identifiers (e.g. 'evt_1a2b3c4d'). Stable and collision-safe
enough for a single-host local tool; opaque so future imports never collide."""

from __future__ import annotations

import uuid


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_clock.py tests/test_ids.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/clock.py junior_sysadmin/ids.py tests/test_clock.py tests/test_ids.py
git commit -m "feat: clock and opaque-id helpers

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: Path resolution with lab-boundary guard

Per *Lab Portability*: stored paths are lab-relative; absolute paths are never persisted. This module maps between the two and enforces the "paths inside the lab" preflight from *Recovery and Events*. Used now for the lab directory and by M1+ for qcow2 artifacts.

**Files:**
- Create: `junior_sysadmin/paths.py`
- Test: `tests/test_paths.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_paths.py
import pytest

from junior_sysadmin import paths


def test_lab_root_is_under_projects(tmp_path):
    root = paths.lab_root(tmp_path, "corp-lab")
    assert root == tmp_path / "projects" / "corp-lab"


def test_resolve_inside_ok(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    target = paths.resolve(root, "goldens/winxp.qcow2")
    assert target == (root / "goldens" / "winxp.qcow2").resolve()


def test_resolve_escape_rejected(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    with pytest.raises(ValueError):
        paths.resolve(root, "../outside.qcow2")


def test_relativize_roundtrip(tmp_path):
    root = tmp_path / "lab"
    root.mkdir()
    target = root / "slots" / "ws01" / "overlay.qcow2"
    rel = paths.relativize(root, target)
    assert rel == "slots/ws01/overlay.qcow2"
    assert paths.resolve(root, rel) == target.resolve()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_paths.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.paths'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/paths.py
"""Lab-relative path mapping with an inside-the-lab guard.

The lab directory is the unit of portability; persisted paths are always relative
to the lab root and resolved against it at runtime. resolve() refuses any path
that escapes the lab root (the 'paths inside the lab' preflight).
"""

from __future__ import annotations

from pathlib import Path


def lab_root(workspace_root: Path, slug: str) -> Path:
    return Path(workspace_root) / "projects" / slug


def is_inside(root: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def resolve(root: Path, rel: str) -> Path:
    """Resolve a lab-relative path to an absolute one, guarding against escape."""
    target = (Path(root) / rel).resolve()
    if not is_inside(root, target):
        raise ValueError(f"path {rel!r} escapes lab root {root}")
    return target


def relativize(root: Path, target: Path) -> str:
    """Return target as a POSIX path relative to the lab root."""
    rel = Path(target).resolve().relative_to(Path(root).resolve())
    return rel.as_posix()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_paths.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/paths.py tests/test_paths.py
git commit -m "feat: lab-relative path resolution with boundary guard

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Manifest (`lab.json`) dataclasses + atomic read/write

The `lab.json` manifest is the source of truth. M0 populates only `project`, but the manifest must round-trip `goldens`/`slots`/`management_vms` verbatim (as raw lists) so M1+ data is never lost. Writes are atomic (temp-then-replace) per *Recovery and Events*, so a crash never leaves a half-written manifest.

**Files:**
- Create: `junior_sysadmin/manifest.py`
- Test: `tests/test_manifest.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_manifest.py
import json

from junior_sysadmin.manifest import (
    SCHEMA_VERSION,
    Lab,
    Network,
    Project,
    read_lab,
    write_lab,
)


def _sample_lab() -> Lab:
    return Lab(
        schema_version=SCHEMA_VERSION,
        project=Project(
            name="Corp Lab",
            slug="corp-lab",
            network=Network(
                mode="socket-mcast",
                mcast_address="239.12.34.56",
                bind_address="127.0.0.1",
                mac_prefix="52:54:0c:22",
            ),
            created_at="2026-06-06T12:00:00Z",
        ),
        goldens=[],
        slots=[],
        management_vms=[],
    )


def test_write_then_read_roundtrip(tmp_path):
    lab = _sample_lab()
    write_lab(tmp_path, lab)
    assert (tmp_path / "lab.json").exists()
    back = read_lab(tmp_path)
    assert back == lab


def test_write_is_atomic_no_tmp_left(tmp_path):
    write_lab(tmp_path, _sample_lab())
    leftovers = list(tmp_path.glob("lab.json.tmp*"))
    assert leftovers == []


def test_unknown_future_lists_round_trip_verbatim(tmp_path):
    lab = _sample_lab()
    lab.goldens = [{"id": "gld_01", "name": "winxp", "future_field": 42}]
    write_lab(tmp_path, lab)
    on_disk = json.loads((tmp_path / "lab.json").read_text())
    assert on_disk["goldens"][0]["future_field"] == 42
    assert read_lab(tmp_path).goldens == lab.goldens


def test_schema_version_present(tmp_path):
    write_lab(tmp_path, _sample_lab())
    on_disk = json.loads((tmp_path / "lab.json").read_text())
    assert on_disk["schema_version"] == SCHEMA_VERSION
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_manifest.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.manifest'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/manifest.py
"""lab.json: the portable source-of-truth manifest for one lab.

M0 models only the project block. goldens/slots/management_vms are carried as
raw lists of dicts so they round-trip verbatim — M1+ can populate them without a
manifest migration. Writes are atomic (temp file + os.replace).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1
MANIFEST_NAME = "lab.json"


@dataclass
class Network:
    mode: str
    mcast_address: str
    bind_address: str
    mac_prefix: str

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "mcast_address": self.mcast_address,
            "bind_address": self.bind_address,
            "mac_prefix": self.mac_prefix,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Network":
        return cls(
            mode=d["mode"],
            mcast_address=d["mcast_address"],
            bind_address=d["bind_address"],
            mac_prefix=d["mac_prefix"],
        )


@dataclass
class Project:
    name: str
    slug: str
    network: Network
    created_at: str

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "slug": self.slug,
            "network": self.network.to_dict(),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        return cls(
            name=d["name"],
            slug=d["slug"],
            network=Network.from_dict(d["network"]),
            created_at=d["created_at"],
        )


@dataclass
class Lab:
    schema_version: int
    project: Project
    goldens: list = field(default_factory=list)
    slots: list = field(default_factory=list)
    management_vms: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "project": self.project.to_dict(),
            "goldens": self.goldens,
            "slots": self.slots,
            "management_vms": self.management_vms,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Lab":
        return cls(
            schema_version=d["schema_version"],
            project=Project.from_dict(d["project"]),
            goldens=d.get("goldens", []),
            slots=d.get("slots", []),
            management_vms=d.get("management_vms", []),
        )


def write_lab(lab_root: Path, lab: Lab) -> None:
    lab_root = Path(lab_root)
    lab_root.mkdir(parents=True, exist_ok=True)
    target = lab_root / MANIFEST_NAME
    tmp = lab_root / f"{MANIFEST_NAME}.tmp"
    tmp.write_text(json.dumps(lab.to_dict(), indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)


def read_lab(lab_root: Path) -> Lab:
    data = json.loads((Path(lab_root) / MANIFEST_NAME).read_text(encoding="utf-8"))
    return Lab.from_dict(data)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_manifest.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/manifest.py tests/test_manifest.py
git commit -m "feat: lab.json manifest dataclasses with atomic read/write

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: Events (`events.jsonl`) append + read

Per *Recovery and Events*: a per-lab append-only `events.jsonl` (one JSON object per line) travels with the portable lab. Event fields are fixed by the spec.

**Files:**
- Create: `junior_sysadmin/events.py`
- Test: `tests/test_events.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_events.py
from junior_sysadmin.events import Event, append_event, read_events


def _event(message: str) -> Event:
    return Event(
        id="evt_aaaaaaaa",
        correlation_id="cor_bbbbbbbb",
        timestamp="2026-06-06T12:00:00Z",
        severity="info",
        actor="operator",
        target_type="project",
        target_id="corp-lab",
        operation="project.create",
        status="ok",
        message=message,
        affected_artifacts=["lab.json"],
        preserved_artifacts=[],
        remediation=None,
    )


def test_append_creates_one_line_per_event(tmp_path):
    append_event(tmp_path, _event("first"))
    append_event(tmp_path, _event("second"))
    lines = (tmp_path / "events.jsonl").read_text().strip().splitlines()
    assert len(lines) == 2


def test_read_events_roundtrip_in_order(tmp_path):
    append_event(tmp_path, _event("first"))
    append_event(tmp_path, _event("second"))
    events = read_events(tmp_path)
    assert [e.message for e in events] == ["first", "second"]
    assert events[0].affected_artifacts == ["lab.json"]
    assert events[0].remediation is None


def test_read_missing_file_is_empty(tmp_path):
    assert read_events(tmp_path) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_events.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.events'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/events.py
"""Per-lab append-only event log (events.jsonl), one JSON object per line.

Fields are fixed by PLAN.md (Recovery and Events). The log travels with the
portable lab; the global index ingests it for cross-lab queries.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

EVENTS_NAME = "events.jsonl"


@dataclass
class Event:
    id: str
    correlation_id: str
    timestamp: str
    severity: str
    actor: str
    target_type: str
    target_id: str | None
    operation: str
    status: str
    message: str
    affected_artifacts: list
    preserved_artifacts: list
    remediation: str | None


def append_event(lab_root: Path, event: Event) -> None:
    lab_root = Path(lab_root)
    lab_root.mkdir(parents=True, exist_ok=True)
    with (lab_root / EVENTS_NAME).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(event)) + "\n")


def read_events(lab_root: Path) -> list[Event]:
    path = Path(lab_root) / EVENTS_NAME
    if not path.exists():
        return []
    events: list[Event] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            events.append(Event(**json.loads(line)))
    return events
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_events.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/events.py tests/test_events.py
git commit -m "feat: per-lab events.jsonl append and read

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7: Global SQLite index + rebuild

Per *Manifest Schema*: a global SQLite index is derived from per-lab `lab.json` + `events.jsonl` purely for cross-lab listing and fast queries, and is **fully rebuildable** by scanning the workspace. Losing the index loses nothing.

**Files:**
- Create: `junior_sysadmin/index.py`
- Test: `tests/test_index.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_index.py
from junior_sysadmin.events import Event, append_event
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import Lab, Network, Project, SCHEMA_VERSION, write_lab


def _lab(slug: str, name: str) -> Lab:
    return Lab(
        schema_version=SCHEMA_VERSION,
        project=Project(
            name=name,
            slug=slug,
            network=Network("socket-mcast", "239.1.2.3", "127.0.0.1", "52:54:aa:bb"),
            created_at="2026-06-06T12:00:00Z",
        ),
    )


def _event(slug: str) -> Event:
    return Event(
        id=f"evt_{slug}", correlation_id="cor_x", timestamp="2026-06-06T12:00:00Z",
        severity="info", actor="operator", target_type="project", target_id=slug,
        operation="project.create", status="ok", message="created",
        affected_artifacts=[], preserved_artifacts=[], remediation=None,
    )


def test_upsert_and_list_projects(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                       "2026-06-06T12:00:00Z", "projects/corp-lab")
    rows = idx.list_projects()
    assert len(rows) == 1
    assert rows[0]["slug"] == "corp-lab"
    assert rows[0]["name"] == "Corp Lab"


def test_upsert_is_idempotent(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    for _ in range(2):
        idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                           "2026-06-06T12:00:00Z", "projects/corp-lab")
    assert len(idx.list_projects()) == 1


def test_delete_project(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.upsert_project("corp-lab", "Corp Lab", "239.1.2.3", "52:54:aa:bb",
                       "2026-06-06T12:00:00Z", "projects/corp-lab")
    idx.delete_project("corp-lab")
    assert idx.list_projects() == []


def test_ingest_and_list_events(tmp_path):
    idx = Index.open(tmp_path / "index.db")
    idx.ingest_event("corp-lab", _event("corp-lab"))
    idx.ingest_event("corp-lab", _event("corp-lab"))  # same id -> ignored
    rows = idx.list_events()
    assert len(rows) == 1
    assert rows[0]["project_slug"] == "corp-lab"


def test_rebuild_from_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    for slug, name in [("corp-lab", "Corp Lab"), ("home-lab", "Home Lab")]:
        root = workspace / "projects" / slug
        write_lab(root, _lab(slug, name))
        append_event(root, _event(slug))
    db = tmp_path / "index.db"
    # Pre-seed with stale data that rebuild must clear.
    idx = Index.open(db)
    idx.upsert_project("ghost", "Ghost", "239.9.9.9", "52:54:ff:ff",
                       "2020-01-01T00:00:00Z", "projects/ghost")
    idx.rebuild(workspace)
    slugs = sorted(r["slug"] for r in idx.list_projects())
    assert slugs == ["corp-lab", "home-lab"]
    assert len(idx.list_events()) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_index.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.index'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/index.py
"""Global SQLite index — a derived, rebuildable cache over per-lab manifests and
event logs. It is never the source of truth: rebuild() repopulates it entirely by
scanning workspace/projects/*/lab.json + events.jsonl.
"""

from __future__ import annotations

import sqlite3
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

    @classmethod
    def open(cls, db_path: Path) -> "Index":
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.executescript(_SCHEMA)
        conn.commit()
        return cls(conn)

    def close(self) -> None:
        self.conn.close()

    def upsert_project(self, slug: str, name: str, mcast_address: str,
                       mac_prefix: str, created_at: str, rel_path: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO projects "
            "(slug, name, mcast_address, mac_prefix, created_at, rel_path) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (slug, name, mcast_address, mac_prefix, created_at, rel_path),
        )
        self.conn.commit()

    def delete_project(self, slug: str) -> None:
        self.conn.execute("DELETE FROM projects WHERE slug = ?", (slug,))
        self.conn.commit()

    def list_projects(self) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM projects ORDER BY created_at, slug")
        return [dict(r) for r in cur.fetchall()]

    def ingest_event(self, project_slug: str, event: Event) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO events "
            "(id, project_slug, correlation_id, timestamp, severity, actor, "
            " target_type, target_id, operation, status, message) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event.id, project_slug, event.correlation_id, event.timestamp,
             event.severity, event.actor, event.target_type, event.target_id,
             event.operation, event.status, event.message),
        )
        self.conn.commit()

    def list_events(self, project_slug: str | None = None) -> list[dict]:
        if project_slug is None:
            cur = self.conn.execute(
                "SELECT * FROM events ORDER BY timestamp, id")
        else:
            cur = self.conn.execute(
                "SELECT * FROM events WHERE project_slug = ? ORDER BY timestamp, id",
                (project_slug,))
        return [dict(r) for r in cur.fetchall()]

    def rebuild(self, workspace_root: Path) -> None:
        self.conn.execute("DELETE FROM projects")
        self.conn.execute("DELETE FROM events")
        projects_dir = Path(workspace_root) / "projects"
        if projects_dir.exists():
            for lab_json in sorted(projects_dir.glob("*/lab.json")):
                root = lab_json.parent
                lab = read_lab(root)
                p = lab.project
                self.conn.execute(
                    "INSERT OR REPLACE INTO projects "
                    "(slug, name, mcast_address, mac_prefix, created_at, rel_path) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (p.slug, p.name, p.network.mcast_address, p.network.mac_prefix,
                     p.created_at, f"projects/{p.slug}"),
                )
                for ev in read_events(root):
                    self.conn.execute(
                        "INSERT OR IGNORE INTO events "
                        "(id, project_slug, correlation_id, timestamp, severity, "
                        " actor, target_type, target_id, operation, status, message) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (ev.id, p.slug, ev.correlation_id, ev.timestamp, ev.severity,
                         ev.actor, ev.target_type, ev.target_id, ev.operation,
                         ev.status, ev.message),
                    )
        self.conn.commit()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_index.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/index.py tests/test_index.py
git commit -m "feat: rebuildable global SQLite index over labs and events

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8: Project CRUD service

Wires the pieces together: create writes the manifest (source of truth), derives portable network params, seeds `events.jsonl`, and updates the index; delete removes the lab dir and the index row. A fixed `now_iso` is injectable for deterministic tests.

**Files:**
- Create: `junior_sysadmin/projects.py`
- Test: `tests/test_projects.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_projects.py
import pytest

from junior_sysadmin import paths, projects
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import read_lab


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    return workspace, idx


def test_create_writes_manifest_events_and_index(env):
    workspace, idx = env
    lab = projects.create_project(workspace, "Corp Lab", idx,
                                  now_iso="2026-06-06T12:00:00Z")
    root = paths.lab_root(workspace, "corp-lab")
    # Manifest on disk and returned object agree.
    assert read_lab(root) == lab
    assert lab.project.slug == "corp-lab"
    # Portable network params derived and stored.
    assert lab.project.network.mcast_address.startswith("239.")
    assert lab.project.network.mac_prefix.startswith("52:54:")
    # events.jsonl seeded with a create event.
    assert (root / "events.jsonl").exists()
    # Index reflects it.
    rows = idx.list_projects()
    assert [r["slug"] for r in rows] == ["corp-lab"]
    assert any(e["operation"] == "project.create" for e in idx.list_events())


def test_create_duplicate_rejected(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    with pytest.raises(projects.ProjectExistsError):
        projects.create_project(workspace, "Corp Lab", idx)


def test_get_project_returns_lab(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    lab = projects.get_project(workspace, "corp-lab")
    assert lab.project.name == "Corp Lab"


def test_get_missing_raises(env):
    workspace, idx = env
    with pytest.raises(projects.ProjectNotFoundError):
        projects.get_project(workspace, "nope")


def test_delete_removes_dir_and_index_row(env):
    workspace, idx = env
    projects.create_project(workspace, "Corp Lab", idx)
    projects.delete_project(workspace, "corp-lab", idx)
    assert not paths.lab_root(workspace, "corp-lab").exists()
    assert idx.list_projects() == []


def test_delete_missing_raises(env):
    workspace, idx = env
    with pytest.raises(projects.ProjectNotFoundError):
        projects.delete_project(workspace, "nope", idx)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_projects.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.projects'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/projects.py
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
    if root.exists():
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

    root.mkdir(parents=True)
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
    # per-lab log) is removed.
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_projects.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/projects.py tests/test_projects.py
git commit -m "feat: project CRUD service (manifest + events + index)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9: Runtime config

Resolve host-specific runtime config (workspace root, index db path, bind host/port) from env with sane defaults. Per portability rules these are runtime-only and never stored in a lab.

**Files:**
- Create: `junior_sysadmin/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py
from pathlib import Path

from junior_sysadmin.config import Config, load_config


def test_defaults(monkeypatch):
    for var in ("JR_WORKSPACE", "JR_DB", "JR_HOST", "JR_PORT"):
        monkeypatch.delenv(var, raising=False)
    cfg = load_config()
    assert isinstance(cfg, Config)
    assert cfg.workspace_root.name == "workspace"
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8765


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("JR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setenv("JR_DB", str(tmp_path / "i.db"))
    monkeypatch.setenv("JR_HOST", "127.0.0.1")
    monkeypatch.setenv("JR_PORT", "9000")
    cfg = load_config()
    assert cfg.workspace_root == (tmp_path / "ws").resolve()
    assert cfg.db_path == (tmp_path / "i.db").resolve()
    assert cfg.port == 9000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.config'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/config.py
"""Runtime configuration. All values here are host-specific and never persisted
into a lab (PLAN.md: Lab Portability)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    workspace_root: Path
    db_path: Path
    host: str
    port: int


def load_config() -> Config:
    workspace_root = Path(os.environ.get("JR_WORKSPACE", "workspace")).resolve()
    db_path = Path(os.environ.get("JR_DB", "data/index.db")).resolve()
    host = os.environ.get("JR_HOST", "127.0.0.1")
    port = int(os.environ.get("JR_PORT", "8765"))
    return Config(workspace_root=workspace_root, db_path=db_path,
                  host=host, port=port)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/config.py tests/test_config.py
git commit -m "feat: runtime config from env with defaults

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 10: FastAPI app + project routes

A thin HTTP layer over the project service. `create_app(config)` opens the index, rebuilds it from the workspace on startup (the index is derived, so this keeps it consistent with the source of truth), and exposes project CRUD + per-project events. Tested with `TestClient` against a temp workspace.

**Files:**
- Create: `junior_sysadmin/app.py`
- Test: `tests/test_app.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_app.py
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config


@pytest.fixture
def client(tmp_path):
    cfg = Config(
        workspace_root=tmp_path / "workspace",
        db_path=tmp_path / "index.db",
        host="127.0.0.1",
        port=8765,
    )
    return TestClient(create_app(cfg))


def test_list_empty(client):
    r = client.get("/api/projects")
    assert r.status_code == 200
    assert r.json() == []


def test_create_then_list_and_get(client):
    r = client.post("/api/projects", json={"name": "Corp Lab"})
    assert r.status_code == 201
    created = r.json()
    assert created["project"]["slug"] == "corp-lab"

    r = client.get("/api/projects")
    assert [p["slug"] for p in r.json()] == ["corp-lab"]

    r = client.get("/api/projects/corp-lab")
    assert r.status_code == 200
    assert r.json()["project"]["name"] == "Corp Lab"


def test_create_duplicate_conflict(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.post("/api/projects", json={"name": "Corp Lab"})
    assert r.status_code == 409


def test_get_missing_404(client):
    r = client.get("/api/projects/nope")
    assert r.status_code == 404


def test_delete(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.delete("/api/projects/corp-lab")
    assert r.status_code == 204
    assert client.get("/api/projects").json() == []


def test_delete_missing_404(client):
    r = client.delete("/api/projects/nope")
    assert r.status_code == 404


def test_events_endpoint(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.get("/api/projects/corp-lab/events")
    assert r.status_code == 200
    ops = [e["operation"] for e in r.json()]
    assert "project.create" in ops


def test_index_rebuilt_on_startup(tmp_path):
    # A lab written directly to disk (no index) should appear after app startup.
    from junior_sysadmin import projects
    from junior_sysadmin.index import Index
    workspace = tmp_path / "workspace"
    seed_idx = Index.open(tmp_path / "seed.db")
    projects.create_project(workspace, "Seeded", seed_idx)
    seed_idx.close()

    cfg = Config(workspace_root=workspace, db_path=tmp_path / "fresh.db",
                 host="127.0.0.1", port=8765)
    client = TestClient(create_app(cfg))
    assert [p["slug"] for p in client.get("/api/projects").json()] == ["seeded"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_app.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.app'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/app.py
"""FastAPI app factory. Thin HTTP layer over the project service.

The index is derived state, so we rebuild it from the workspace on startup to
stay consistent with the source-of-truth lab.json files.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import projects
from .config import Config
from .index import Index

_STATIC_DIR = Path(__file__).parent / "static"


class CreateProject(BaseModel):
    name: str


def create_app(config: Config) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    index = Index.open(config.db_path)
    index.rebuild(config.workspace_root)
    app.state.config = config
    app.state.index = index

    @app.get("/api/projects")
    def list_projects() -> list[dict]:
        return projects.list_projects(index)

    @app.post("/api/projects", status_code=201)
    def create_project(body: CreateProject) -> dict:
        try:
            lab = projects.create_project(config.workspace_root, body.name, index)
        except projects.ProjectExistsError:
            raise HTTPException(status_code=409, detail="project already exists")
        return lab.to_dict()

    @app.get("/api/projects/{slug}")
    def get_project(slug: str) -> dict:
        try:
            return projects.get_project(config.workspace_root, slug).to_dict()
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")

    @app.delete("/api/projects/{slug}", status_code=204)
    def delete_project(slug: str) -> None:
        try:
            projects.delete_project(config.workspace_root, slug, index)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")

    @app.get("/api/projects/{slug}/events")
    def list_events(slug: str) -> list[dict]:
        # 404 if the project does not exist; otherwise its events from the index.
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        return index.list_events(slug)

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    if _STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    return app
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_app.py -v`
Expected: PASS (8 passed)

Note: the `/` route and static mount reference `static/index.html`, created in Task 12. The API tests above never hit `/`, so they pass now; if `_STATIC_DIR` does not yet exist the `app.mount` is skipped by the guard.

- [ ] **Step 5: Run the full suite**

Run: `pytest -v`
Expected: PASS (all tests from Tasks 2–10)

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app.py
git commit -m "feat: FastAPI app with project CRUD and events endpoints

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 11: uvicorn entrypoint

Make `python -m junior_sysadmin` start the server on the configured host/port.

**Files:**
- Modify (overwrite): `junior_sysadmin/__main__.py`

- [ ] **Step 1: Write the entrypoint**

```python
# junior_sysadmin/__main__.py
"""Entrypoint: python -m junior_sysadmin"""

from __future__ import annotations

import uvicorn

from .app import create_app
from .config import load_config


def main() -> None:
    config = load_config()
    app = create_app(config)
    uvicorn.run(app, host=config.host, port=config.port)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-test that the module imports and builds an app**

Run: `python -c "from junior_sysadmin.app import create_app; from junior_sysadmin.config import load_config; create_app(load_config()); print('app ok')"`
Expected: `app ok` (creates `workspace/` and `data/index.db`, both gitignored)

- [ ] **Step 3: Commit**

```bash
git add junior_sysadmin/__main__.py
git commit -m "feat: uvicorn entrypoint for python -m junior_sysadmin

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 12: Minimal project UI

A no-build vanilla page that lists projects, creates one, deletes one, and shows a selected project's events. Verified manually (frontend is not unit-tested in M0).

**Files:**
- Create: `junior_sysadmin/static/index.html`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/style.css`

- [ ] **Step 1: Create `static/index.html`**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Junior Sysadmin</title>
    <link rel="stylesheet" href="/static/style.css" />
  </head>
  <body>
    <main class="app">
      <header class="topbar">
        <h1>Junior Sysadmin</h1>
        <button id="refresh" type="button">Refresh</button>
      </header>

      <section class="panel">
        <h2>Projects</h2>
        <form id="project-form" class="inline-form">
          <input id="project-name" name="name" placeholder="Project name"
                 autocomplete="off" required />
          <button type="submit">Create</button>
        </form>
        <ul id="projects" class="list"></ul>
      </section>

      <section class="panel">
        <h2 id="events-title">Events</h2>
        <ul id="events" class="list"></ul>
      </section>
    </main>
    <script src="/static/app.js"></script>
  </body>
</html>
```

- [ ] **Step 2: Create `static/app.js`**

```javascript
const api = {
  list: () => fetch("/api/projects").then((r) => r.json()),
  create: (name) =>
    fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  remove: (slug) => fetch(`/api/projects/${slug}`, { method: "DELETE" }),
  events: (slug) => fetch(`/api/projects/${slug}/events`).then((r) => r.json()),
};

async function refreshProjects() {
  const projects = await api.list();
  const ul = document.getElementById("projects");
  ul.innerHTML = "";
  for (const p of projects) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = `${p.name} (${p.slug})`;
    name.className = "link";
    name.onclick = () => showEvents(p.slug, p.name);
    const del = document.createElement("button");
    del.textContent = "Delete";
    del.onclick = async () => {
      if (confirm(`Delete project ${p.slug}? This removes its lab directory.`)) {
        await api.remove(p.slug);
        refreshProjects();
      }
    };
    li.append(name, del);
    ul.append(li);
  }
}

async function showEvents(slug, name) {
  document.getElementById("events-title").textContent = `Events — ${name}`;
  const events = await api.events(slug);
  const ul = document.getElementById("events");
  ul.innerHTML = "";
  for (const e of events) {
    const li = document.createElement("li");
    li.textContent = `[${e.severity}] ${e.timestamp} ${e.operation} — ${e.message}`;
    ul.append(li);
  }
}

document.getElementById("project-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = document.getElementById("project-name");
  const name = input.value.trim();
  if (!name) return;
  const res = await api.create(name);
  if (res.status === 409) alert("A project with that name already exists.");
  input.value = "";
  refreshProjects();
});

document.getElementById("refresh").addEventListener("click", refreshProjects);
refreshProjects();
```

- [ ] **Step 3: Create `static/style.css`**

```css
:root { color-scheme: light dark; font-family: system-ui, sans-serif; }
body { margin: 0; }
.app { max-width: 720px; margin: 0 auto; padding: 1.5rem; }
.topbar { display: flex; justify-content: space-between; align-items: center; }
.panel { margin-top: 1.5rem; }
.inline-form { display: flex; gap: 0.5rem; margin-bottom: 0.75rem; }
.inline-form input { flex: 1; padding: 0.4rem; }
.list { list-style: none; padding: 0; }
.list li { display: flex; justify-content: space-between; align-items: center;
           gap: 0.5rem; padding: 0.4rem 0; border-bottom: 1px solid #8884; }
.link { cursor: pointer; text-decoration: underline; }
button { cursor: pointer; padding: 0.35rem 0.7rem; }
```

- [ ] **Step 4: Manual verification**

Start the server (USER may run, or run locally):

Run: `python -m junior_sysadmin`
Then in another shell:

```bash
curl -s -X POST localhost:8765/api/projects -H 'content-type: application/json' -d '{"name":"Demo Lab"}' | head -c 200
curl -s localhost:8765/api/projects
curl -s localhost:8765/api/projects/demo-lab/events
```

Expected: the POST returns the lab JSON (`"slug": "demo-lab"`), the list shows `demo-lab`, the events list contains a `project.create` event. Open `http://localhost:8765/` in a browser: the project appears, clicking it shows its create event, and Delete (after confirm) removes it. Stop the server with Ctrl+C.

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/static/index.html junior_sysadmin/static/app.js junior_sysadmin/static/style.css
git commit -m "feat: minimal project UI (list/create/delete/events)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Run the full test suite**

Run: `pytest -v`
Expected: all tests pass (network, clock, ids, paths, manifest, events, index, projects, config, app).

- [ ] **Confirm clean tree**

Run: `git status`
Expected: working tree clean (all tasks committed).

---

## Self-Review (spec coverage)

M0 roadmap line: *"FastAPI skeleton; `lab.json` read/write + relative-path resolution; SQLite index + rebuild; `events.jsonl`; project CRUD. No QEMU."*

| M0 requirement | Task(s) |
|----------------|---------|
| FastAPI skeleton | Task 10 (`app.py`), Task 11 (entrypoint) |
| `lab.json` read/write | Task 5 (`manifest.py`, atomic write) |
| relative-path resolution | Task 4 (`paths.py`, with escape guard) |
| SQLite index + rebuild | Task 7 (`index.py`, `rebuild()`) |
| `events.jsonl` | Task 6 (`events.py`); ingested by Task 7; queried in Task 10 |
| project CRUD | Task 8 (service), Task 10 (HTTP), Task 12 (UI) |
| No QEMU | Honored — nothing in M0 launches or references QEMU |

Supporting spec constraints covered: portable deterministic network params (Task 2), opaque IDs + UTC timestamps (Task 3), lab-relative-only / host-specific-data-not-stored (Tasks 4, 9), atomic temp-then-swap writes + event-on-destructive-op + confirmation-on-delete (Tasks 5, 8, 12), rebuildable index = losing it loses nothing (Task 7).

**Not in M0 (deferred to later milestones, by design):** any QEMU/runtime, goldens/slots/management VMs (their lists round-trip verbatim but are not modeled), console multiplexer, control panel, snapshots, answer-media generation.
