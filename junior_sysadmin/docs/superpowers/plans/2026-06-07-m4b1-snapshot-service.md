# M4b-1 — Management VM Snapshot Service Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Offline, disk-only snapshots for management VMs: freeze the current disk into a read-only qcow2 in a snapshot **tree**, restore (branch) the active overlay onto any snapshot, and delete leaf snapshots — all while a VM is stopped, never deleting a disk another node depends on.

**Architecture:** Pure additions to the existing `management.py` domain service. The `Snapshot` dataclass, `ManagementVM.current_parent` and `ManagementVM.snapshots` already exist (added in M4a) and round-trip through `lab.json`. Snapshots are flat qcow2 files in the VM's own directory (`management/<name>/<snap_id>.qcow2`) next to `active.qcow2`, so the qcow2 backing reference is a bare filename (portable, no rebase on rename). "Take a snapshot" = `os.replace` the writable `active.qcow2` to a frozen `<snap_id>.qcow2`, then create a fresh `active.qcow2` overlay backed by it (reusing the M2b relative-backing technique via `runtime.create_overlay`). "Restore" discards the active overlay and re-creates it over a chosen snapshot (branching the tree). "Delete" removes only a snapshot that nothing references (no child snapshot, not the current active's parent) and isn't protected.

**Tech Stack:** Python 3.12 stdlib; reuses M0–M4a (`sessions`, `runtime`, `events`, `ids`, `clock`, `manifest`, `models`). **No new dependencies.** Routes + UI + the gated real-QEMU snapshot test are **M4b-2** (this plan is the service half only; verified end-to-end with `FakeRuntime`).

---

## Spec references

Implements the **snapshot** half of **M4** of `PLAN.md` (*Management VM* — "Has a persistent disk and snapshots"). The M4a plan explicitly deferred the snapshot tree to M4b:

> **Snapshot model defined now, operations in M4b.** The `Snapshot` dataclass + `ManagementVM.snapshots`/`current_parent` exist in M4a (round-trip), so M4b only adds the tree operations.

### Design decisions baked into this plan

- **Offline, disk-only.** Snapshot and restore require the VM to be **stopped** (running is reconciled via `sessions.is_running`). No RAM/`savevm` state — this matches the `stopped ↔ running` model and the qcow2 overlay layout.
- **Flat layout, relative backing.** Snapshot qcow2 files live in `management/<name>/` beside `active.qcow2`. Because they share a directory, the qcow2 `backing` reference is just `<snap_id>.qcow2` — a freeze (`os.replace active → snap`) never invalidates the moved file's own relative backing, and no `qemu-img rebase` is ever needed. This reuses the M2b portability fix (`QemuRuntime.create_overlay` runs `cwd=path.parent` so a relative backing is stored).
- **Snapshot tree.** Each `Snapshot.parent` is the `current_parent` at the moment it was taken. Restoring to an older snapshot and snapshotting again creates a branch automatically.
- **Take a snapshot** (`snapshot_mvm`): freeze the writable leaf `active.qcow2` to `<snap_id>.qcow2` (`Snapshot.parent = current_parent`), then create a new `active.qcow2` overlay backed by it; set `current_parent = <snap_id>`.
- **Restore** (`restore_mvm`): discard `active.qcow2`, re-create it as an overlay over the chosen snapshot; set `current_parent = <snap_id>`. Other snapshots are preserved (branch).
- **Delete is leaves-only and safe** (`delete_snapshot`): a snapshot is deletable only if **no snapshot has it as a parent** AND it is **not the current active's parent** (`current_parent`) AND it is **not protected**. Given those, the snapshot is provably absent from the active backing chain, so deletion is safe even while the VM runs (no stopped-guard needed).
- **Protected flag** (`set_snapshot_protected`): toggles `Snapshot.protected` so an operator can pin a clean baseline against accidental deletion. The field already exists on the model; this makes the delete guard meaningful.
- **No new error types.** Reuse the M4a `MgmtError` family: `MgmtNotFoundError` for an unknown snapshot id (→404 in M4b-2), `MgmtStateError` for guard violations — running, has-children, protected (→409 in M4b-2).
- **Status already exposes the tree.** `mvm_status` returns `m.to_dict()`, which already includes `current_parent` and `snapshots`. No status change needed; M4b-2 renders it.

## File Structure (M4b-1)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/management.py` | (modify) add `_find_snapshot`, `snapshot_mvm`, `restore_mvm`, `delete_snapshot`, `set_snapshot_protected`; import `os` + `Snapshot` |
| `tests/test_management_snapshots.py` | (create) unit tests (FakeRuntime) for snapshot / restore / delete / protect |

---

## Task 1: Take a snapshot (freeze active → tree node, new writable leaf)

`snapshot_mvm` freezes the current `active.qcow2` into a read-only `<snap_id>.qcow2`, records a `Snapshot` whose `parent` is the prior `current_parent`, then creates a fresh `active.qcow2` overlay backed by the new snapshot (relative backing). Requires the VM stopped.

**Files:**
- Modify: `junior_sysadmin/management.py`
- Test: `tests/test_management_snapshots.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_management_snapshots.py
import pytest

from junior_sysadmin import management, projects
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    rt = FakeRuntime()
    iso = tmp_path / "win.iso"; iso.write_text("iso")
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    return workspace, idx, rt, m


def test_snapshot_freezes_active_and_creates_new_leaf(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    snap = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt,
                                   label="clean", now_iso="2026-06-07T00:00:00Z")
    snap_rel = f"management/dc01/{snap.id}.qcow2"
    assert snap.label == "clean" and snap.parent is None
    assert snap.disk == snap_rel
    assert (root / snap_rel).exists()              # frozen snapshot file
    assert (root / m.active_disk).exists()         # fresh writable leaf
    # the new active overlays the snapshot via a RELATIVE (bare-filename) backing
    assert rt.disks[str(root / m.active_disk)]["backing"] == f"{snap.id}.qcow2"
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert st["current_parent"] == snap.id
    assert [s["id"] for s in st["snapshots"]] == [snap.id]
    assert any(e["operation"] == "mvm.snapshot" for e in idx.list_events())


def test_second_snapshot_chains_parent(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    assert b.parent == a.id                        # linear chain a -> b
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert st["current_parent"] == b.id
    assert {s["id"] for s in st["snapshots"]} == {a.id, b.id}


def test_snapshot_requires_stopped(env):
    workspace, idx, rt, m = env
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    with pytest.raises(management.MgmtStateError):
        management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="x")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.management' has no attribute 'snapshot_mvm'`

- [ ] **Step 3: Modify imports + add `_find_snapshot` and `snapshot_mvm` to `junior_sysadmin/management.py`**

Change the stdlib import block at the top of the file from:

```python
import shutil
from pathlib import Path
```

to:

```python
import os
import shutil
from pathlib import Path
```

Change the models import from:

```python
from .models import Hardware, ManagementVM, QemuOpts
```

to:

```python
from .models import Hardware, ManagementVM, QemuOpts, Snapshot
```

Append to the end of the file:

```python
def _find_snapshot(m: ManagementVM, snapshot_id: str) -> Snapshot:
    for s in m.snapshots:
        if s.id == snapshot_id:
            return s
    raise MgmtNotFoundError(snapshot_id)


def snapshot_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                 runtime: Runtime, *, label: str, description: str = "",
                 now_iso: str | None = None) -> Snapshot:
    """Freeze the current writable disk into a read-only snapshot and start a
    fresh writable overlay on top of it. Requires the VM stopped."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before taking a snapshot")
    snap_id = new_id("snp")
    snap_rel = f"management/{m.name}/{snap_id}.qcow2"
    active_abs = root / m.active_disk
    os.replace(active_abs, root / snap_rel)                 # freeze current leaf
    backing_rel = os.path.relpath(root / snap_rel, active_abs.parent)
    runtime.create_overlay(active_abs, Path(backing_rel))   # fresh writable leaf
    snap = Snapshot(id=snap_id, label=label, description=description,
                    disk=snap_rel, parent=m.current_parent, protected=False,
                    created_at=now_iso or utcnow_iso())
    m.snapshots.append(snap)
    m.current_parent = snap_id
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot",
          f"Snapshot '{label}' of {m.name}", affected=[snap_rel], now=now_iso)
    return snap
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/management.py tests/test_management_snapshots.py
git commit -m "feat: management VM snapshots - take snapshot (freeze active, new leaf)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: Restore to a snapshot (branch the tree)

`restore_mvm` discards the current `active.qcow2` and re-creates it as an overlay over the chosen snapshot, setting `current_parent` to that snapshot. Other snapshots are preserved (this is what branches the tree). Requires the VM stopped; unknown snapshot id raises `MgmtNotFoundError`.

**Files:**
- Modify: `junior_sysadmin/management.py`
- Test: `tests/test_management_snapshots.py`

- [ ] **Step 1: Write the failing test (append to `tests/test_management_snapshots.py`)**

```python
def test_restore_rebases_active_to_snapshot_and_branches(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    out = management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id,
                                 now_iso="2026-06-07T01:00:00Z")
    assert out.current_parent == a.id
    # active now overlays A again (relative backing), branching off A
    assert rt.disks[str(root / m.active_disk)]["backing"] == f"{a.id}.qcow2"
    # both snapshots preserved (B kept as a separate branch)
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert {s["id"] for s in st["snapshots"]} == {a.id, b.id}
    assert any(e["operation"] == "mvm.restore" for e in idx.list_events())


def test_restore_unknown_snapshot_raises_not_found(env):
    workspace, idx, rt, m = env
    with pytest.raises(management.MgmtNotFoundError):
        management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, "snp_nope")


def test_restore_requires_stopped(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    with pytest.raises(management.MgmtStateError):
        management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.management' has no attribute 'restore_mvm'`

- [ ] **Step 3: Append `restore_mvm` to `junior_sysadmin/management.py`**

```python
def restore_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                runtime: Runtime, snapshot_id: str,
                now_iso: str | None = None) -> ManagementVM:
    """Discard the current writable overlay and re-create it over `snapshot_id`,
    branching the tree. Requires the VM stopped."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before restoring")
    active_abs = root / m.active_disk
    active_abs.unlink(missing_ok=True)
    backing_rel = os.path.relpath(root / s.disk, active_abs.parent)
    runtime.create_overlay(active_abs, Path(backing_rel))
    m.current_parent = snapshot_id
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.restore",
          f"Restored {m.name} to snapshot '{s.label}'",
          severity="warning", affected=[m.active_disk], now=now_iso)
    return m
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/management.py tests/test_management_snapshots.py
git commit -m "feat: management VM snapshots - restore (branch active onto snapshot)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Delete (leaves-only, safe) + protect toggle

`delete_snapshot` removes a snapshot only when nothing depends on it: no snapshot has it as a parent, it is not the current active's parent (`current_parent`), and it is not protected. `set_snapshot_protected` toggles the `protected` flag.

**Files:**
- Modify: `junior_sysadmin/management.py`
- Test: `tests/test_management_snapshots.py`

- [ ] **Step 1: Write the failing test (append to `tests/test_management_snapshots.py`)**

```python
def test_delete_leaf_snapshot(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    # restore to A so B is a childless leaf the active no longer overlays
    management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)
    management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id,
                              now_iso="2026-06-07T02:00:00Z")
    assert not (root / b.disk).exists()
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert [s["id"] for s in st["snapshots"]] == [a.id]
    assert any(e["operation"] == "mvm.snapshot.delete" for e in idx.list_events())


def test_delete_rejects_snapshot_with_child(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")  # child of A
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, a.id)


def test_delete_rejects_current_active_parent(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    # active overlays A (current_parent == a) -> not deletable
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, a.id)


def test_protected_snapshot_cannot_be_deleted(env):
    workspace, idx, rt, m = env
    a = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "corp-lab", m.id, idx, rt, label="b")
    management.restore_mvm(workspace, "corp-lab", m.id, idx, rt, a.id)  # b now a leaf
    out = management.set_snapshot_protected(workspace, "corp-lab", m.id, idx, b.id, True)
    assert out.protected is True
    with pytest.raises(management.MgmtStateError):
        management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id)
    # unprotect -> deletable again
    management.set_snapshot_protected(workspace, "corp-lab", m.id, idx, b.id, False)
    management.delete_snapshot(workspace, "corp-lab", m.id, idx, b.id)
    st = management.mvm_status(workspace, "corp-lab", m.id, rt)
    assert [s["id"] for s in st["snapshots"]] == [a.id]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.management' has no attribute 'delete_snapshot'`

- [ ] **Step 3: Append `delete_snapshot` and `set_snapshot_protected` to `junior_sysadmin/management.py`**

```python
def delete_snapshot(workspace_root: Path, slug: str, mvm_id: str, index: Index,
                    snapshot_id: str, now_iso: str | None = None) -> None:
    """Delete a snapshot only when nothing depends on it: no child snapshot, not
    the current active's parent, and not protected. Those guarantee the snapshot
    is absent from the active backing chain, so removing its file is safe."""
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    if s.protected:
        raise MgmtStateError("snapshot is protected")
    if any(o.parent == snapshot_id for o in m.snapshots) or m.current_parent == snapshot_id:
        raise MgmtStateError("snapshot has children; delete leaves only")
    (root / s.disk).unlink(missing_ok=True)
    m.snapshots = [o for o in m.snapshots if o.id != snapshot_id]
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot.delete",
          f"Deleted snapshot '{s.label}' of {m.name}",
          severity="warning", affected=[s.disk], now=now_iso)


def set_snapshot_protected(workspace_root: Path, slug: str, mvm_id: str,
                           index: Index, snapshot_id: str, protected: bool,
                           now_iso: str | None = None) -> Snapshot:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    s = _find_snapshot(m, snapshot_id)
    s.protected = protected
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.snapshot.protect",
          f"{'Protected' if protected else 'Unprotected'} snapshot '{s.label}'",
          now=now_iso)
    return s
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_management_snapshots.py -v`
Expected: PASS (10 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/management.py tests/test_management_snapshots.py
git commit -m "feat: management VM snapshots - leaves-only delete + protect toggle

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass (prior count + 10 new snapshot tests).

- [ ] **Clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

| Requirement | Task(s) |
|---|---|
| Offline (stopped) snapshot of the persistent disk | Task 1 (`snapshot_mvm` + stopped guard) |
| Snapshot tree (`parent` = prior `current_parent`) | Task 1 (chain), Task 2 (branch) |
| Flat layout + relative (bare-filename) backing, no rebase | Task 1 (`os.replace` + `create_overlay`), asserted in tests |
| Restore active onto any snapshot, preserving others (branch) | Task 2 (`restore_mvm`) |
| Unknown snapshot → not-found; restore requires stopped | Task 2 (`MgmtNotFoundError`, `MgmtStateError`) |
| Delete leaves only, never a depended-on disk | Task 3 (`delete_snapshot` child + `current_parent` guard) |
| Protected snapshots can't be deleted | Task 3 (`set_snapshot_protected` + protected guard) |
| Tree exposed for UI | Already via `mvm_status` (`current_parent` + `snapshots`); rendered in **M4b-2** |

**Deliberately deferred to M4b-2:**
- FastAPI routes (`POST .../snapshot`, `POST .../restore`, `DELETE .../snapshots/{sid}`, protect toggle) with `MgmtNotFoundError`→404 / `MgmtStateError`→409 mapping.
- UI snapshot-tree panel (take / restore / delete / protect).
- Gated real-QEMU snapshot test (boot → write → snapshot → write → restore → verify backing chain + disks on disk).

**Deliberately out of scope (whole M4b):**
- Live/RAM snapshots (`savevm`/migrate) — chosen offline disk-only.
- Recursive subtree delete — leaves-only by design.
