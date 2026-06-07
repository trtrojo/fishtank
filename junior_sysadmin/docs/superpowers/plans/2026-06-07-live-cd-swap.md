# Live CD Swapping Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an operator mount/eject any ISO into any running VM (slot, management VM, golden builder) at any time, persisted to the manifest.

**Architecture:** Every VM launches with one always-present removable CD-ROM (`cd0`/qdev id `cd0dev`). A QMP `blockdev-change-medium`/`eject` op changes its medium live. A single kind-agnostic `media.set_cd` persists the chosen ISO to the VM's manifest field and applies it live when running — mirroring the existing `power.py` channel. ISOs come from the project `isos/` library, with a dependency-free raw-body upload.

**Tech Stack:** Python 3.12, FastAPI, QEMU/QMP (unix socket), pytest + FakeRuntime; React + TypeScript + Vite + Vitest frontend.

**Spec:** `docs/superpowers/specs/2026-06-07-live-cd-swap-design.md`

---

## File Structure

**Backend (`junior_sysadmin/`):**
- `runtime.py` (modify) — always-present `cd0` drive + new `cd_boot` flag in `build_qemu_argv`; `change_medium` op + pure `_medium_command` helper; `CD_DRIVE_ID`/`CD_DEVICE_ID` constants.
- `goldens.py` (modify) — builder `_launch` sets `cd_boot`.
- `management.py` (modify) — `_launch_spec` sets `cd_boot`.
- `slots.py` (modify) — `_launch_spec` routes the user CD (`lc.cd`) through `cd_iso` (not `cds[]`).
- `media.py` (**create**) — `resolve_iso`, `set_cd`, `MediaError`/`MediaNotFoundError`, kind→field dispatch, event emit.
- `app.py` (modify) — `GET`/`POST /isos`, `POST /cd`, `cd` field on `/vms`.
- `tests/fakes.py` (modify) — `FakeRuntime.change_medium` recorder.

**Frontend (`web/src/`):**
- `api/client.ts` (modify) — `isos.list/upload/remove`, `cd.set`.
- `api/types.ts` (modify) — `cd` on slot & golden VM types.
- `store/normalize.ts` (modify) — surface `cd` in `normGolden`/`normSlot`.
- `store/useLab.ts` (modify) — `isos` state loaded with the lab; `loadIsos`/`uploadIso`/`deleteIso`/`setCd`.
- `views/Isos.tsx` (**create**) — ISO library view: list, sizes, mounted-by badges, drag/drop upload, guarded delete.
- `App.tsx` + `shell/Sidebar.tsx` (modify) — register the "ISOs" view + nav entry/count.
- `views/ConsoleView.tsx` (modify) — quick CD mount/eject/upload control in the toolbar.

---

## Task 1: Runtime — always-present swappable CD drive + `cd_boot`

**Files:**
- Modify: `junior_sysadmin/runtime.py` (`LaunchSpec` ~line 31-40, `build_qemu_argv` lines 43-79)
- Test: `tests/test_runtime_argv.py`, `tests/test_runtime_argv_slot.py`

- [ ] **Step 1: Update the failing tests for the new CD argv format**

In `tests/test_runtime_argv.py`, replace `test_cd_iso_and_boot_order` (lines 46-49) with these three tests:

```python
def test_cd_iso_sets_medium_in_cd0():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso"))
    assert ("-drive", "if=none,id=cd0,media=cdrom,file=/lab/isos/winxp.iso,read-only=on") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert "order=dc" not in argv                      # medium present, but boot not requested


def test_empty_cd_drive_always_present():
    argv = build_qemu_argv(_spec())                    # no cd_iso
    assert ("-drive", "if=none,id=cd0,media=cdrom") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert "order=dc" not in argv


def test_cd_boot_requests_boot_order():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso", cd_boot=True))
    assert ("-boot", "order=dc") in _pairs(argv)
```

In `tests/test_runtime_argv_slot.py`, replace `test_golden_builder_cd_iso_unchanged` (lines 40-43) with:

```python
def test_builder_cd_iso_new_format_with_boot():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso", cd_boot=True))
    assert ("-drive", "if=none,id=cd0,media=cdrom,file=/lab/isos/winxp.iso,read-only=on") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert ("-boot", "order=dc") in _pairs(argv)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_runtime_argv.py tests/test_runtime_argv_slot.py -q`
Expected: FAIL — `LaunchSpec` has no `cd_boot`, and the old `media=cdrom` strings no longer match.

- [ ] **Step 3: Add constants + `cd_boot` field, rewrite the CD argv block**

In `runtime.py`, add module constants just above `class LaunchSpec` (after the imports, ~line 19):

```python
CD_DRIVE_ID = "cd0"       # block-backend node id of the swappable CD
CD_DEVICE_ID = "cd0dev"   # qdev id QMP addresses for medium changes
```

In `LaunchSpec`, add the field next to `cd_iso` (after line 31):

```python
    cd_boot: bool = False           # add -boot order=dc (installers boot the CD)
```

In `build_qemu_argv`, replace the existing CD block (lines 52-53):

```python
    if spec.cd_iso:
        argv += ["-drive", f"file={spec.cd_iso},media=cdrom", "-boot", "order=dc"]
```

with the always-present swappable drive:

```python
    cd_drive = f"if=none,id={CD_DRIVE_ID},media=cdrom"
    if spec.cd_iso:
        cd_drive += f",file={spec.cd_iso},read-only=on"
    argv += ["-drive", cd_drive,
             "-device", f"ide-cd,drive={CD_DRIVE_ID},id={CD_DEVICE_ID}"]
    if spec.cd_boot:
        argv += ["-boot", "order=dc"]
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_runtime_argv.py tests/test_runtime_argv_slot.py -q`
Expected: PASS (including the unchanged `test_cds_each_with_id` and `test_slot_does_not_boot_from_cd`).

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/runtime.py tests/test_runtime_argv.py tests/test_runtime_argv_slot.py
git commit -m "feat(runtime): always-present swappable cd0 drive + cd_boot flag"
```

---

## Task 2: Wire `cd_boot` into the three launch builders

Boot-from-CD must be preserved for installers (builder, management) and stay off for slots, now that boot order is driven by `cd_boot` instead of `cd_iso` presence.

**Files:**
- Modify: `junior_sysadmin/goldens.py:122-130`, `junior_sysadmin/management.py:154-166`, `junior_sysadmin/slots.py:229-254`
- Test: `tests/test_goldens_builder.py:27`, `tests/test_management_runtime.py:31`, `tests/test_slots_runtime.py`

- [ ] **Step 1: Add assertions that builders/management request CD boot and slots do not**

In `tests/test_goldens_builder.py`, after line 27 (`assert spec.cd_iso.endswith("winxp.iso")`) add:

```python
    assert spec.cd_boot is True                  # installer boots from the CD
```

In `tests/test_management_runtime.py`, after line 31 (`assert spec.cd_iso.endswith("win2003.iso")`) add:

```python
    assert spec.cd_boot is True                  # install CD boots first
```

In `tests/test_slots_runtime.py`, find the test that builds a slot launch spec (the one constructing the spec around line 26) and add, after the spec is obtained:

```python
    assert spec.cd_boot is False                 # slots boot the installed disk, not the CD
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_goldens_builder.py tests/test_management_runtime.py tests/test_slots_runtime.py -q`
Expected: FAIL — `cd_boot` defaults to `False`, so the builder/management assertions fail.

- [ ] **Step 3: Set `cd_boot` in each builder**

In `goldens.py`, in `start_builder`'s `LaunchSpec(...)` (line 123-130), add after `cd_iso=cd,`:

```python
        cd_boot=cd is not None,
```

In `management.py`, in `_launch_spec`'s `LaunchSpec(...)` (line 157-166), add after `cd_iso=cd,`:

```python
        cd_boot=cd is not None,
```

In `slots.py` `_launch_spec` (lines 235-254), replace the user-CD handling. Change:

```python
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
```

to (the user CD becomes the medium of the swappable `cd0`; only `answercd` stays in `cds`; slots never boot from CD):

```python
    cd_iso = str((root / lc.cd).resolve()) if lc.cd else None
    return LaunchSpec(
        name=f"junior:{s.id}",
        disk=str((root / s.deploy.overlay).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=golden.qemu.disk_bus, nic_model=golden.qemu.nic_model,
        ram_mb=ram, cpu=cpu,
        cd_iso=cd_iso,
        mac=s.identity.mac,
        inner_mcast=network.mcast_address(slug), inner_port=network.mcast_port(slug),
        floppy=floppy, cds=cds, extra_args=list(golden.qemu.extra_args),
    )
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_goldens_builder.py tests/test_management_runtime.py tests/test_slots_runtime.py tests/test_slots_qemu.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py junior_sysadmin/management.py junior_sysadmin/slots.py \
        tests/test_goldens_builder.py tests/test_management_runtime.py tests/test_slots_runtime.py
git commit -m "feat: route each VM kind's CD through cd0, preserve installer boot order"
```

---

## Task 3: Runtime — `change_medium` QMP op + pure command helper + FakeRuntime

**Files:**
- Modify: `junior_sysadmin/runtime.py` (`Runtime` Protocol ~line 104, `QemuRuntime` after `qmp_execute`)
- Modify: `tests/fakes.py`
- Test: `tests/test_runtime_medium.py` (create)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_runtime_medium.py`:

```python
from pathlib import Path

from junior_sysadmin.runtime import QemuRuntime, _medium_command


def test_mount_uses_blockdev_change_medium():
    cmd, args = _medium_command("/lab/isos/tools.iso")
    assert cmd == "blockdev-change-medium"
    assert args == {"id": "cd0dev", "filename": "/lab/isos/tools.iso",
                    "format": "raw", "read-only-mode": "read-only"}


def test_eject_uses_eject_with_force():
    cmd, args = _medium_command(None)
    assert cmd == "eject"
    assert args == {"id": "cd0dev", "force": True}


def test_change_medium_routes_through_qmp_execute(monkeypatch):
    rt = QemuRuntime()
    calls = []
    monkeypatch.setattr(
        rt, "qmp_execute",
        lambda qmp, command, arguments=None: calls.append((str(qmp), command, arguments)) or {"return": {}})
    rt.change_medium(Path("/run/x.qmp"), "/lab/isos/a.iso")
    assert calls == [("/run/x.qmp", "blockdev-change-medium",
                      {"id": "cd0dev", "filename": "/lab/isos/a.iso",
                       "format": "raw", "read-only-mode": "read-only"})]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_runtime_medium.py -q`
Expected: FAIL — `_medium_command` and `change_medium` do not exist.

- [ ] **Step 3: Implement the helper, Protocol method, and QemuRuntime method**

In `runtime.py`, add the pure helper near the other module functions (e.g. after `kvm_available`):

```python
def _medium_command(iso_path: str | None) -> tuple[str, dict]:
    """QMP (command, arguments) to load an ISO into — or eject — the swappable
    cd0 drive. None ejects (force opens a guest-locked tray); a path inserts a
    read-only medium."""
    if iso_path is None:
        return "eject", {"id": CD_DEVICE_ID, "force": True}
    return "blockdev-change-medium", {
        "id": CD_DEVICE_ID, "filename": iso_path,
        "format": "raw", "read-only-mode": "read-only",
    }
```

In the `Runtime` Protocol, add after `qmp_execute` (line 104-105):

```python
    def change_medium(self, qmp_path: Path, iso_path: str | None) -> None: ...
```

In `QemuRuntime`, add after `qmp_execute` (after line 213):

```python
    def change_medium(self, qmp_path: Path, iso_path: str | None) -> None:
        command, arguments = _medium_command(iso_path)
        self.qmp_execute(qmp_path, command, arguments)
```

- [ ] **Step 4: Add the FakeRuntime recorder**

In `tests/fakes.py`, in `FakeRuntime.__init__`, add after `self.qmp_commands` (line ~18):

```python
        self.media_changes: list[tuple[str, str | None]] = []   # (qmp_path, iso|None)
```

Add the method after `qmp_execute`:

```python
    def change_medium(self, qmp_path, iso_path: str | None) -> None:
        self.media_changes.append((str(qmp_path), iso_path))
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_runtime_medium.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/runtime.py tests/fakes.py tests/test_runtime_medium.py
git commit -m "feat(runtime): change_medium QMP op for the swappable CD"
```

---

## Task 4: `media.py` — kind-agnostic mount/eject + persistence

**Files:**
- Create: `junior_sysadmin/media.py`
- Test: `tests/test_media.py` (create)

- [ ] **Step 1: Write the failing unit tests for the pure pieces**

Create `tests/test_media.py`:

```python
import pytest

from junior_sysadmin import media


def test_resolve_iso_accepts_isos_file(tmp_path):
    (tmp_path / "isos").mkdir()
    (tmp_path / "isos" / "a.iso").write_text("x")
    assert media.resolve_iso(tmp_path, "isos/a.iso") == tmp_path / "isos" / "a.iso"


def test_resolve_iso_rejects_outside_isos(tmp_path):
    (tmp_path / "other.iso").write_text("x")
    with pytest.raises(media.MediaError):
        media.resolve_iso(tmp_path, "other.iso")


def test_resolve_iso_rejects_lab_escape(tmp_path):
    with pytest.raises(ValueError):
        media.resolve_iso(tmp_path, "isos/../../etc/passwd")


def test_resolve_iso_missing_file(tmp_path):
    (tmp_path / "isos").mkdir()
    with pytest.raises(media.MediaError):
        media.resolve_iso(tmp_path, "isos/nope.iso")


def test_set_field_per_kind():
    slot = {"launch_config": {}}
    media._set_field(slot, "slot", "isos/a.iso")
    assert slot["launch_config"]["cd"] == "isos/a.iso"

    mvm = {}
    media._set_field(mvm, "management", "isos/b.iso")
    assert mvm["cd"] == "isos/b.iso"

    g = {"builder": {"install_iso": "isos/old.iso"}}
    media._set_field(g, "golden", None)
    assert g["builder"]["install_iso"] is None


def test_set_field_golden_without_builder_raises():
    with pytest.raises(media.MediaError):
        media._set_field({}, "golden", "isos/a.iso")


def test_iso_mounts_groups_by_path():
    class _Lab:
        slots = [{"id": "s1", "hostname": "WS1", "launch_config": {"cd": "isos/a.iso"}}]
        management_vms = [{"id": "m1", "name": "dc01", "cd": "isos/a.iso"}]
        goldens = [{"id": "g1", "name": "w10", "builder": {"install_iso": "isos/b.iso"}}]
    mounts = media.iso_mounts(_Lab)
    assert {x["id"] for x in mounts["isos/a.iso"]} == {"s1", "m1"}
    assert mounts["isos/b.iso"][0]["id"] == "g1"
    assert "isos/none.iso" not in mounts
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_media.py -q`
Expected: FAIL — module `media` does not exist.

- [ ] **Step 3: Implement `media.py`**

Create `junior_sysadmin/media.py`:

```python
"""Kind-agnostic CD media channel.

Mount or eject an ISO in the single swappable cd0 drive of any VM (slot,
management VM, golden builder), persist the choice to that VM's manifest field
so it re-mounts on next boot, and apply it live via QMP when the VM is running.
Mirrors power.py: one channel for every VM kind, dispatching on `kind` only
where the manifest stores the path differently.
"""

from __future__ import annotations

from pathlib import Path

from . import paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import read_lab, write_lab
from .runtime import Runtime


class MediaError(Exception):
    pass


class MediaNotFoundError(MediaError):
    pass


# kind -> (manifest list attribute on Lab, event target_type)
_KIND_LIST = {"slot": "slots", "management": "management_vms", "golden": "goldens"}


def resolve_iso(root: Path, iso_rel: str) -> Path:
    """Resolve an isos/-relative ISO to an absolute path, guarding that it stays
    inside the project's isos/ directory and the file exists."""
    if iso_rel != "isos" and not iso_rel.startswith("isos/"):
        raise MediaError(f"ISO path must be under isos/: {iso_rel!r}")
    p = paths.resolve(root, iso_rel)        # raises ValueError on lab-escape
    if not p.is_file():
        raise MediaError(f"ISO not found: {iso_rel}")
    return p


def _set_field(d: dict, kind: str, cd_rel: str | None) -> None:
    if kind == "slot":
        d.setdefault("launch_config", {})["cd"] = cd_rel
    elif kind == "management":
        d["cd"] = cd_rel
    elif kind == "golden":
        if not d.get("builder"):
            raise MediaError("golden has no builder to mount a CD into")
        d["builder"]["install_iso"] = cd_rel
    else:
        raise MediaError(f"unknown VM kind {kind!r}")


def set_cd(workspace_root: Path, slug: str, kind: str, vm_id: str, index: Index,
           runtime: Runtime, cd_rel: str | None,
           now_iso: str | None = None) -> bool:
    """Mount `cd_rel` (an isos/ path) or eject (None) in `vm_id`'s swappable CD.
    Persists the choice to the VM's manifest field, applies it live if the VM is
    running, and returns whether it was applied live."""
    if kind not in _KIND_LIST:
        raise MediaError(f"unknown VM kind {kind!r}")
    root = paths.lab_root(workspace_root, slug)
    if not root.exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    if cd_rel is not None:
        resolve_iso(root, cd_rel)           # validate before mutating

    lab = read_lab(root)
    items = getattr(lab, _KIND_LIST[kind])
    d = next((x for x in items if x["id"] == vm_id), None)
    if d is None:
        raise MediaNotFoundError(vm_id)
    _set_field(d, kind, cd_rel)
    write_lab(root, lab)

    applied = False
    if sessions.is_running(root, vm_id, runtime):
        s = sessions.read_session(root, vm_id)
        iso_abs = str(resolve_iso(root, cd_rel)) if cd_rel else None
        runtime.change_medium(Path(s["qmp"]), iso_abs)
        applied = True

    message = "Ejected CD" if cd_rel is None else f"Mounted {cd_rel}"
    _emit(root, slug, index, kind, vm_id, message, now_iso)
    return applied


def iso_mounts(lab) -> dict[str, list[dict]]:
    """Map each referenced ISO (its isos/ rel path) to the VMs that mount it,
    as [{kind, id, name}]. Powers the library's 'mounted by' badges and the
    delete guard."""
    out: dict[str, list[dict]] = {}

    def add(cd_rel, kind, vid, name):
        if cd_rel:
            out.setdefault(cd_rel, []).append({"kind": kind, "id": vid, "name": name})

    for d in lab.slots:
        add(d.get("launch_config", {}).get("cd"), "slot", d["id"],
            d.get("hostname") or d.get("name"))
    for d in lab.management_vms:
        add(d.get("cd"), "management", d["id"], d.get("name"))
    for d in lab.goldens:
        b = d.get("builder")
        if b:
            add(b.get("install_iso"), "golden", d["id"], d.get("name"))
    return out


def _emit(root: Path, slug: str, index: Index, kind: str, vm_id: str,
          message: str, now: str | None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity="info", actor="operator",
        target_type=kind, target_id=vm_id, operation="vm.cd",
        status="ok", message=message, affected_artifacts=[],
        preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_media.py -q`
Expected: PASS. (The persist + live-apply path is covered end-to-end by the endpoint tests in Task 6.)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/media.py tests/test_media.py
git commit -m "feat(media): kind-agnostic CD mount/eject + manifest persistence"
```

---

## Task 5: API — ISO library listing + dependency-free upload

`python-multipart` is not installed; uploads use the raw request body with the filename as a query param, avoiding a new dependency.

**Files:**
- Modify: `junior_sysadmin/app.py` (imports near line 10-20; add endpoints in the slots/managements region, e.g. after line 369)
- Test: `tests/test_app_isos.py` (create)

- [ ] **Step 1: Write the failing endpoint tests**

Create `tests/test_app_isos.py`:

```python
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from tests.fakes import FakeRuntime


@pytest.fixture
def client(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    c = TestClient(create_app(cfg, runtime=FakeRuntime()))
    c.post("/api/projects", json={"name": "Corp Lab"})
    return c


def test_list_isos_empty(client):
    assert client.get("/api/projects/corp-lab/isos").json() == []


def test_upload_then_list(client):
    r = client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISO-DATA")
    assert r.status_code == 201
    assert r.json() == {"name": "tools.iso", "size": 8}
    listing = client.get("/api/projects/corp-lab/isos").json()
    assert listing == [{"name": "tools.iso", "size": 8, "mounted_by": []}]


def test_upload_rejects_traversal(client):
    r = client.post("/api/projects/corp-lab/isos?name=../escape.iso", content=b"x")
    assert r.status_code == 400


def test_upload_rejects_non_iso(client):
    r = client.post("/api/projects/corp-lab/isos?name=notes.txt", content=b"x")
    assert r.status_code == 400


def test_isos_unknown_project_404(client):
    assert client.get("/api/projects/nope/isos").status_code == 404


def test_delete_unmounted_iso(client):
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"x")
    assert client.delete("/api/projects/corp-lab/isos/tools.iso").status_code == 204
    assert client.get("/api/projects/corp-lab/isos").json() == []


def test_delete_missing_iso_404(client):
    assert client.delete("/api/projects/corp-lab/isos/ghost.iso").status_code == 404


def test_mounted_by_and_delete_guard(client, tmp_path):
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"x")
    base = tmp_path / "base.iso"; base.write_text("i")
    mid = client.post("/api/projects/corp-lab/managements",
                      json={"name": "dc01", "install_iso": str(base), "disk_size_gb": 20}).json()["id"]
    client.post("/api/projects/corp-lab/cd",
                json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    listing = client.get("/api/projects/corp-lab/isos").json()
    tools = next(i for i in listing if i["name"] == "tools.iso")
    assert tools["mounted_by"][0]["id"] == mid
    r = client.delete("/api/projects/corp-lab/isos/tools.iso")
    assert r.status_code == 409
```

Note: `test_mounted_by_and_delete_guard` exercises `POST /cd` (Task 6) too, so it
passes only once both Task 5 and Task 6 are implemented. Run it at the end of
Task 6.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_app_isos.py -q`
Expected: FAIL — endpoints return 404 (routes not defined).

- [ ] **Step 3: Add imports and the three ISO endpoints**

In `app.py`, change the FastAPI import (line 11) to include `Request`:

```python
from fastapi import FastAPI, HTTPException, Request
```

Add `media` to the service import (line 15) — used here for `iso_mounts` and again
for `/cd` in Task 6:

```python
from . import goldens, management, media, power, projects, slots
```

(`read_lab` is already imported at line 18.)

Add these endpoints after the `/vms` / `bulk_power` block (after line 407, still inside `create_app`):

```python
    @app.get("/api/projects/{slug}/isos")
    def list_isos(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        root = config.workspace_root / "projects" / slug
        isos_dir = root / "isos"
        if not isos_dir.is_dir():
            return []
        mounts = media.iso_mounts(read_lab(root))
        return [{"name": p.name, "size": p.stat().st_size,
                 "mounted_by": mounts.get(f"isos/{p.name}", [])}
                for p in sorted(isos_dir.iterdir())
                if p.is_file() and p.suffix.lower() == ".iso"]

    @app.post("/api/projects/{slug}/isos", status_code=201)
    async def upload_iso(slug: str, name: str, request: Request) -> dict:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        if Path(name).name != name or name.startswith(".") \
                or not name.lower().endswith(".iso"):
            raise HTTPException(status_code=400, detail="invalid ISO filename")
        isos_dir = config.workspace_root / "projects" / slug / "isos"
        isos_dir.mkdir(parents=True, exist_ok=True)
        dest = isos_dir / name
        with dest.open("wb") as fh:
            async for chunk in request.stream():
                fh.write(chunk)
        return {"name": name, "size": dest.stat().st_size}

    @app.delete("/api/projects/{slug}/isos/{name}", status_code=204)
    def delete_iso(slug: str, name: str) -> None:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        if Path(name).name != name:
            raise HTTPException(status_code=400, detail="invalid ISO filename")
        root = config.workspace_root / "projects" / slug
        dest = root / "isos" / name
        if not dest.is_file():
            raise HTTPException(status_code=404, detail="iso not found")
        mounts = media.iso_mounts(read_lab(root)).get(f"isos/{name}", [])
        if mounts:
            names = ", ".join(m["name"] for m in mounts)
            raise HTTPException(status_code=409,
                                detail=f"ISO is mounted by {names}; eject it first")
        dest.unlink()
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_app_isos.py -q --deselect tests/test_app_isos.py::test_mounted_by_and_delete_guard`
Expected: PASS. (`test_mounted_by_and_delete_guard` depends on `POST /cd` from Task 6 — it runs green at the end of Task 6.)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_isos.py
git commit -m "feat(api): isos library list (mounted_by) + raw-body upload + guarded delete"
```

---

## Task 6: API — `POST /cd` endpoint + `cd` on `/vms`

**Files:**
- Modify: `junior_sysadmin/app.py` (import `media` line ~15; `SetCd` model near line 90; `/vms` loop lines 351-368; new endpoint)
- Test: `tests/test_app_cd.py` (create)

- [ ] **Step 1: Write the failing endpoint tests**

Create `tests/test_app_cd.py`:

```python
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from tests.fakes import FakeRuntime


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    c = TestClient(create_app(cfg, runtime=rt))
    c.post("/api/projects", json={"name": "Corp Lab"})
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    mid = c.post("/api/projects/corp-lab/managements",
                 json={"name": "dc01", "install_iso": str(iso), "disk_size_gb": 20}).json()["id"]
    return c, rt, mid


def test_mount_persists_and_reports_not_live_when_stopped(ctx):
    client, rt, mid = ctx
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISODATA")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "applied_live": False}
    assert rt.media_changes == []                          # not running -> no live change
    vms = client.get("/api/projects/corp-lab/vms").json()
    assert next(v for v in vms if v["id"] == mid)["cd"] == "isos/tools.iso"


def test_mount_applies_live_when_running(ctx):
    client, rt, mid = ctx
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISODATA")
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    assert r.json()["applied_live"] is True
    assert len(rt.media_changes) == 1
    assert rt.media_changes[0][1].endswith("isos/tools.iso")


def test_eject_sets_null_and_changes_medium_to_none(ctx):
    client, rt, mid = ctx
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": None})
    assert r.json()["applied_live"] is True
    assert rt.media_changes[-1][1] is None
    vms = client.get("/api/projects/corp-lab/vms").json()
    assert next(v for v in vms if v["id"] == mid)["cd"] is None


def test_mount_missing_iso_400(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/ghost.iso"})
    assert r.status_code == 400


def test_unknown_vm_404(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": "mvm_nope", "iso": None})
    assert r.status_code == 404
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_app_cd.py -q`
Expected: FAIL — `/cd` route missing and `/vms` has no `cd` key.

- [ ] **Step 3: Import `media`, add the `SetCd` model, the `cd` field, and the endpoint**

In `app.py`, `media` is already imported (Task 5). Add the request model next to
the other `BaseModel`s (after `PowerRequest`, line ~92):

```python
class SetCd(BaseModel):
    kind: str
    id: str
    iso: str | None = None
```

In `list_vms` (lines 351-368), add a `cd` to each appended dict:
- golden branch (after line 357), add to the dict: `"cd": (d.get("builder") or {}).get("install_iso")`
- slot branch (after line 362), add: `"cd": d.get("launch_config", {}).get("cd")`
- management branch (after line 368), add: `"cd": d.get("cd")`

For example the golden append becomes:

```python
            vms.append({"kind": "golden", "id": d["id"], "name": st["name"],
                        "state": st["state"], "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port"),
                        "cd": (d.get("builder") or {}).get("install_iso")})
```

Apply the analogous one-line `"cd": …` addition to the slot and management appends.

Add the endpoint after `bulk_power` (after line 407):

```python
    @app.post("/api/projects/{slug}/cd")
    def set_cd(slug: str, body: SetCd) -> dict:
        try:
            applied = media.set_cd(config.workspace_root, slug, body.kind, body.id,
                                   index, runtime, body.iso)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except media.MediaNotFoundError:
            raise HTTPException(status_code=404, detail="vm not found")
        except (media.MediaError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"ok": True, "applied_live": applied}
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_app_cd.py tests/test_app_vms.py tests/test_app_isos.py -q`
Expected: PASS — including `test_mounted_by_and_delete_guard` (deferred from Task 5) and the existing `/vms` tests with the added `cd` key.

- [ ] **Step 5: Run the full backend suite**

Run: `python -m pytest -q`
Expected: PASS — confirms no regression across runtime/slots/management/console tests.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_cd.py
git commit -m "feat(api): POST /cd mount/eject endpoint + cd field on /vms"
```

---

## Task 7: Frontend — client API + types

**Files:**
- Modify: `web/src/api/client.ts` (after the `control` block, line ~85), `web/src/api/types.ts` (slot line ~14, golden line ~8)
- Test: `web/src/test/client.test.ts`

- [ ] **Step 1: Write the failing client tests**

In `web/src/test/client.test.ts`, add:

```typescript
test("isos.list GETs the library", async () => {
  const f = mockFetch([{ name: "a.iso", size: 10 }]);
  await api.isos.list("rt");
  expect(f).toHaveBeenCalledWith("/api/projects/rt/isos", undefined);
});

test("isos.upload POSTs raw file body with name query", async () => {
  const f = mockFetch({ name: "a.iso", size: 3 });
  const file = new File([new Uint8Array([1, 2, 3])], "a.iso");
  await api.isos.upload("rt", file);
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/isos?name=a.iso");
  expect(opts.method).toBe("POST");
  expect(opts.body).toBe(file);
});

test("isos.remove DELETEs the file", async () => {
  const f = mockFetch({}, true, 204);
  await api.isos.remove("rt", "a.iso");
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/isos/a.iso");
  expect(opts.method).toBe("DELETE");
});

test("cd.set POSTs kind/id/iso", async () => {
  const f = mockFetch({ ok: true, applied_live: true });
  await api.cd.set("rt", { kind: "management", id: "m1", iso: "isos/x.iso" });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/cd");
  expect(opts.method).toBe("POST");
  expect(JSON.parse(opts.body)).toEqual({ kind: "management", id: "m1", iso: "isos/x.iso" });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd web && npx vitest run src/test/client.test.ts`
Expected: FAIL — `api.isos` / `api.cd` are undefined.

- [ ] **Step 3: Add the client methods**

In `web/src/api/client.ts`, add after the `control` block (line ~85, before `consoleBasePath`):

```typescript
  isos: {
    list: (slug: string) =>
      req<{ name: string; size: number; mounted_by: { kind: string; id: string; name: string }[] }[]>(`${P(slug)}/isos`),
    upload: (slug: string, file: File) =>
      req<{ name: string; size: number }>(
        `${P(slug)}/isos?name=${encodeURIComponent(file.name)}`,
        { method: "POST", body: file }),
    remove: (slug: string, name: string) =>
      req<void>(`${P(slug)}/isos/${encodeURIComponent(name)}`, del),
  },
  cd: {
    set: (slug: string, b: { kind: string; id: string; iso: string | null }) =>
      req<{ ok: boolean; applied_live: boolean }>(`${P(slug)}/cd`, post(b)),
  },
```

In `web/src/api/types.ts`, add `cd: string | null;` to the slot type (line ~14) and golden type (line ~8), matching the existing mvm `cd` field (line 25). For example the slot type gains:

```typescript
  cd: string | null;
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd web && npx vitest run src/test/client.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/api/client.ts web/src/api/types.ts web/src/test/client.test.ts
git commit -m "feat(web): isos + cd client API and cd on vm types"
```

---

## Task 8: Frontend — store (isos state + cd normalizers + actions)

**Files:**
- Modify: `web/src/store/normalize.ts` (add `cd` to `normGolden`/`normSlot`), `web/src/store/useLab.ts` (isos state, reload, actions)
- Test: `web/src/test/store.test.ts`

- [ ] **Step 1: Write the failing store tests + isos mock**

In `web/src/test/store.test.ts`, add an `api.isos.list` mock to `beforeEach` (so `reload`'s `Promise.all` resolves):

```typescript
  vi.spyOn(api.isos, "list").mockResolvedValue([]);
```

Extend the normalizer tests:

```typescript
test("normGolden carries builder install_iso as cd", () => {
  const g = normGolden({ id: "g1", name: "w10", state: "draft", running: false,
    builder: { install_iso: "isos/win.iso" } });
  expect(g.cd).toBe("isos/win.iso");
});

test("normSlot carries launch_config cd", () => {
  const raw = { id: "s1", name: "a", hostname: "WIN-A1", golden_id: "g1", state: "deployed",
    identity: { mac: "x", role: null }, running: false, launch_config: { cd: "isos/t.iso" } };
  expect(normSlot(raw, "win10").cd).toBe("isos/t.iso");
});
```

Add store action tests:

```typescript
test("setCd maps uid kind→power and posts via api.cd.set", async () => {
  const set = vi.spyOn(api.cd, "set").mockResolvedValue({ ok: true, applied_live: false });
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.setCd("mgmt:m1", "isos/tools.iso"); });
  expect(set).toHaveBeenCalledWith("rt", { kind: "management", id: "m1", iso: "isos/tools.iso" });
});

test("deleteIso calls api.isos.remove", async () => {
  const rm = vi.spyOn(api.isos, "remove").mockResolvedValue(undefined as any);
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.deleteIso("tools.iso"); });
  expect(rm).toHaveBeenCalledWith("rt", "tools.iso");
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd web && npx vitest run src/test/store.test.ts`
Expected: FAIL — `normGolden().cd`/`normSlot().cd` undefined; `setCd`/`deleteIso` not on the store.

- [ ] **Step 3: Add `cd` to the normalizers**

In `web/src/store/normalize.ts`, add `cd` to the returned objects:

```typescript
// in normGolden's return object:
    cd: raw.builder?.install_iso ?? null,
```
```typescript
// in normSlot's return object:
    cd: raw.launch_config?.cd ?? null,
```

- [ ] **Step 4: Add isos state, reload, and actions to the store**

In `web/src/store/useLab.ts`:

- Add ISO state near the other `useState` hooks (after line 19):

```typescript
  const [isos, setIsos] = useState<{ name: string; size: number; mounted_by: { kind: string; id: string; name: string }[] }[]>([]);
```

- In `reload`, add `api.isos.list(slug)` to the `Promise.all` and set it. Change the destructuring (line 44-47) to:

```typescript
      const [gRaw, sRaw, mRaw, eRaw, iRaw] = await Promise.all([
        api.goldens.list(slug), api.slots.list(slug),
        api.managements.list(slug), api.projects.events(slug),
        api.isos.list(slug),
      ]);
```

and after `const events = eRaw.map(normEvent);` add:

```typescript
      setIsos(iRaw);
```

- In `switchProject` (line ~108), reset isos alongside the other resets: add `setIsos([]);`.

- Add to the returned store object (near `power`, line ~109-116):

```typescript
    isos,
    loadIsos: () => api.isos.list(activeSlug).then(setIsos),
    uploadIso: (file: File) => api.isos.upload(activeSlug, file).then(() => api.isos.list(activeSlug).then(setIsos)),
    deleteIso: (name: string) => run(() => api.isos.remove(activeSlug, name)).then(() => api.isos.list(activeSlug).then(setIsos)),
    setCd: (uid: string, iso: string | null) => {
      const { kind, id } = splitUid(uid);
      return run(() => api.cd.set(activeSlug, { kind: kindMap(kind).power, id, iso }));
    },
```

(`run(...)` is the existing helper that performs the call and refreshes the lab; reuse it exactly as the other actions do.)

- [ ] **Step 5: Run the store tests to verify they pass**

Run: `cd web && npx vitest run src/test/store.test.ts`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add web/src/store/normalize.ts web/src/store/useLab.ts web/src/test/store.test.ts
git commit -m "feat(web): isos store state, cd normalizers, mount/upload/delete actions"
```

---

## Task 9: Frontend — ISO Library view + nav entry

**Files:**
- Create: `web/src/views/Isos.tsx`
- Modify: `web/src/App.tsx` (view switch), `web/src/shell/Sidebar.tsx` (NAV + counts)

- [ ] **Step 1: Create the ISO Library view**

Create `web/src/views/Isos.tsx`:

```tsx
import { useRef, useState } from "react";
import type { LabStore } from "../store/useLab";
import { type Tokens, MONO } from "../ui/tokens";
import { Btn } from "../ui/components";
import { ConfirmDialog } from "../ui/ConfirmDialog";

function fmtSize(n: number): string {
  if (n >= 1e9) return (n / 1e9).toFixed(1) + " GB";
  if (n >= 1e6) return (n / 1e6).toFixed(0) + " MB";
  if (n >= 1e3) return (n / 1e3).toFixed(0) + " KB";
  return n + " B";
}

export function IsosView({ L, t }: { L: LabStore; t: Tokens }) {
  const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
  const [drag, setDrag] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const upload = (files: FileList | null) => {
    for (const f of Array.from(files ?? []))
      if (f.name.toLowerCase().endsWith(".iso")) L.uploadIso(f);
  };

  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 0, padding: 16, gap: 12 }}>
      <ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
        onCancel={() => setConfirm(null)}
        onConfirm={() => { confirm?.run(); setConfirm(null); }} />

      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ fontFamily: MONO, fontSize: 13, color: t.txt, fontWeight: 600 }}>ISO library</span>
        <div style={{ flex: 1 }} />
        <Btn t={t} size="sm" variant="primary" onClick={() => fileRef.current?.click()}>Upload ISO</Btn>
        <input ref={fileRef} type="file" accept=".iso" multiple style={{ display: "none" }}
          onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        style={{ flex: 1, minHeight: 0, overflow: "auto", borderRadius: 8,
          border: `1px dashed ${drag ? t.accent : t.line}`, background: drag ? t.accentSoft : t.panel }}>
        {L.isos.length === 0 ? (
          <div style={{ padding: 40, textAlign: "center", fontFamily: MONO, fontSize: 12, color: t.txt3 }}>
            No ISOs. Drop files here or use Upload.
          </div>
        ) : L.isos.map((iso) => (
          <div key={iso.name} style={{ display: "flex", alignItems: "center", gap: 10, padding: "9px 12px", borderBottom: `1px solid ${t.lineSoft}` }}>
            <span style={{ fontFamily: MONO, fontSize: 12, color: t.txt, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{iso.name}</span>
            <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3, width: 70, textAlign: "right" }}>{fmtSize(iso.size)}</span>
            {iso.mounted_by.map((m) => (
              <span key={m.id} title="mounted by" style={{ fontFamily: MONO, fontSize: 10, color: t.accent, background: t.accentSoft, borderRadius: 4, padding: "2px 6px" }}>
                {m.name}
              </span>
            ))}
            <Btn t={t} size="sm" variant="subtle"
              disabled={iso.mounted_by.length > 0}
              title={iso.mounted_by.length > 0 ? "Eject from all VMs first" : "Delete ISO"}
              onClick={() => setConfirm({ title: `Delete ${iso.name}?`, run: () => L.deleteIso(iso.name) })}>
              Delete
            </Btn>
          </div>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Wire the view into `App.tsx`**

In `web/src/App.tsx`, import the view and add it to the `View` switch:

```tsx
import { IsosView } from "./views/Isos";
```

```tsx
    L.view === "isos" ? IsosView :
```

(insert the line in the `View =` chain, e.g. right after the `"mgmt"` branch).

- [ ] **Step 3: Add the nav entry + count in `Sidebar.tsx`**

In `web/src/shell/Sidebar.tsx`, add to the `NAV` array (line 6-12):

```typescript
  ["isos", "ISOs", true],
```

(place it after the `"mgmt"` row). Add the count to the `counts` map (line 31-35):

```typescript
    isos: L.isos.length,
```

- [ ] **Step 4: Typecheck + build**

Run: `cd web && npm run build`
Expected: PASS — confirms `IsosView`, `L.isos[].mounted_by`, `L.uploadIso`, `L.deleteIso`, and the new tokens/props all typecheck.

- [ ] **Step 5: Commit**

```bash
git add web/src/views/Isos.tsx web/src/App.tsx web/src/shell/Sidebar.tsx
git commit -m "feat(web): ISO library view with upload, mounted-by badges, guarded delete"
```

---

## Task 10: Frontend — Console toolbar quick mount control

**Files:**
- Modify: `web/src/views/ConsoleView.tsx`
- Test: `web/src/test/` (build-verified; covered by store tests for the action)

- [ ] **Step 1: Add local state to ConsoleView**

In `web/src/views/ConsoleView.tsx`, after the existing `consoleRef` (line ~12) add:

```tsx
  const fileRef = useRef<HTMLInputElement>(null);
  const [sel, setSel] = useState("");
```

(`useRef`/`useState` are already imported in this file.)

- [ ] **Step 2: Add the CD control to the toolbar**

In the header toolbar, after the `Alt+Tab` button and before the `Close` divider (line ~57), insert. `vm.cd` shows what is mounted; ISOs come from the store (`L.isos`, kept fresh by the lab poll):

```tsx
        <div style={{ width: 1, height: 20, background: t.line, margin: "0 4px" }} />
        <span style={{ fontFamily: MONO, fontSize: 10.5, color: t.txt3 }}>
          CD {vm.cd ? vm.cd.split("/").pop() : "(empty)"}
        </span>
        <select value={sel} onChange={(e) => setSel(e.target.value)}
          style={{ fontFamily: MONO, fontSize: 11, background: t.panel, color: t.txt, border: `1px solid ${t.line}`, borderRadius: 6, padding: "3px 6px" }}>
          <option value="">— select ISO —</option>
          {L.isos.map((i) => <option key={i.name} value={`isos/${i.name}`}>{i.name}</option>)}
        </select>
        <Btn t={t} size="sm" onClick={() => sel && L.setCd(L.consoleUid!, sel)}>Mount</Btn>
        <Btn t={t} size="sm" onClick={() => L.setCd(L.consoleUid!, null)}>Eject</Btn>
        <Btn t={t} size="sm" onClick={() => fileRef.current?.click()}>Upload</Btn>
        <input ref={fileRef} type="file" accept=".iso" style={{ display: "none" }}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) L.uploadIso(f); e.target.value = ""; }} />
```

- [ ] **Step 3: Typecheck + build**

Run: `cd web && npm run build`
Expected: PASS — confirms `vm.cd`, `L.isos`, `L.setCd`, `L.uploadIso` typecheck.

- [ ] **Step 4: Run the full frontend test suite**

Run: `cd web && npx vitest run`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/views/ConsoleView.tsx
git commit -m "feat(web): quick CD mount/eject/upload control in the console toolbar"
```

---

## Task 11: Manual end-to-end verification

**Files:** none (verification only)

- [ ] **Step 1: Build the UI and run the backend**

Run: `cd web && npm run build` then start the app per the project's run instructions (e.g. `python -m junior_sysadmin`). Open Mission Control.

- [ ] **Step 2: Verify the ISO Library view**

Open the **ISOs** nav entry. Drag an `.iso` onto the drop zone (and try the **Upload ISO** button) — it appears in the list with its size. Confirm the sidebar count increments.

- [ ] **Step 3: Verify live mount on a running management VM**

Start a management VM, open its console, pick the ISO from the toolbar dropdown, click **Mount**. Confirm in the guest that the CD appears (or check the QMP `.log` next to the run socket for a `blockdev-change-medium` with no error). In the ISOs view the row now shows a "mounted by" badge with the VM name. Click **Eject** and confirm removal.

- [ ] **Step 4: Verify the delete guard**

In the ISOs view, the **Delete** button is disabled while an ISO is mounted. Eject it, then delete — it disappears and the count decrements. (Deleting a still-mounted ISO via the API returns `409`.)

- [ ] **Step 5: Verify persistence**

Stop and restart the VM; confirm the last-mounted ISO is still attached at boot (the `cd` field survived in `lab.json`).

- [ ] **Step 6: Verify a slot and a golden builder**

Repeat the mount/eject on a running slot and a draft golden builder console to confirm the single channel works for every kind.

---

## Self-Review

**Spec coverage:**
- Always-present empty drive → Task 1. ✓
- `cd_boot` decoupling (slots stay disk-boot) → Task 2. ✓
- `change_medium` QMP op (mount/eject) → Task 3. ✓
- Single `media.set_cd` (validate + persist + live) + `iso_mounts` → Task 4. ✓
- ISO library list (`mounted_by`) + raw-body upload + guarded delete → Task 5. ✓
- `POST /cd` + `cd` on `/vms` → Task 6. ✓
- Client API (`isos.list/upload/remove`, `cd.set`) + types → Task 7. ✓
- Store (isos state, cd normalizers, mount/upload/delete/setCd) → Task 8. ✓
- ISO Library view (list, sizes, mounted-by badges, drag/drop upload, guarded delete) + nav → Task 9. ✓
- Console quick mount control → Task 10. ✓
- Builders included, persisting to `install_iso` → Task 4 `_set_field`; Task 11 step 6. ✓

**Type/name consistency:** `cd_boot` (Tasks 1-2); `CD_DEVICE_ID = "cd0dev"` (Tasks 1,3); `change_medium(qmp_path, iso_path)` (Task 3, used in Task 4); `media.set_cd(workspace_root, slug, kind, vm_id, index, runtime, cd_rel)` and `media.iso_mounts(lab)` (Task 4, called in Tasks 5-6); `FakeRuntime.media_changes` (Task 3, asserted in Task 6); list item shape `{name, size, mounted_by}` (Task 5, typed in Task 7, rendered in Task 9); `api.isos.{list,upload,remove}`/`api.cd.set` (Task 7, used in Tasks 8-10); `L.isos/loadIsos/uploadIso/deleteIso/setCd` (Task 8, used in Tasks 9-10). Consistent.

**Decoupling note:** boot order moved from "`cd_iso` present" to the explicit `cd_boot` flag so routing a slot's CD through `cd0` does not change slot boot behavior (Task 2 preserves builder/management boot-from-CD, slots stay disk-boot).

**Token check:** all referenced theme tokens (`panel`, `accent`, `accentSoft`, `line`, `lineSoft`, `txt`/`txt2`/`txt3`) exist in `tokens.ts`; the earlier `bg2` typo was corrected to `panel`. `Btn` supports `disabled`/`title`/`variant`/`size`.

**Assumption (from spec):** the `ide-cd` device attaches regardless of `disk_bus`. Verified harmless in the gated `test_runtime_qemu.py` smoke (Task 6 step 5 / Task 11).
