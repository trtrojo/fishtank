# M4b-2 — Management VM Snapshot Routes + UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose the M4b-1 snapshot service over HTTP and the web UI — take / restore / delete / protect snapshots from the management-VM panel — and prove the flat overlay-tree design end-to-end with a gated real-QEMU test.

**Architecture:** Thin FastAPI routes nested under the existing plural `managements` segment that delegate straight to `management.snapshot_mvm` / `restore_mvm` / `delete_snapshot` / `set_snapshot_protected`, reusing the M4a error→HTTP mapping (`MgmtNotFoundError`→404, `MgmtStateError`→409, `MgmtError`→400). The snapshot tree is already returned by `mvm_status` (`current_parent` + `snapshots`), so `list_mvms` already carries it to the browser; the UI renders a nested snapshot list inside each VM row with per-snapshot Restore / Protect / Delete and a Snapshot button. A gated real-QEMU test exercises the chain with real `qemu-img` (relative backing, boots the overlay, restore rewires the branch).

**Tech Stack:** Python 3.12 + FastAPI/pydantic; vanilla JS (no build step); reuses M0–M4b-1 (`management`, `sessions`, `runtime`, `console`). **No new dependencies.** QEMU 8.2 + `qemu-img` for the gated test.

---

## Spec references

Completes **M4** of `PLAN.md` (*Management VM* — "Has a persistent disk and snapshots"). M4b-1 implemented the service and explicitly deferred the wiring:

> **Deliberately deferred to M4b-2:** FastAPI routes (`POST .../snapshot`, restore, delete, protect) with `MgmtNotFoundError`→404 / `MgmtStateError`→409 mapping; UI snapshot-tree panel; gated real-QEMU snapshot test.

### Design decisions baked into this plan

- **Routes nested under the VM, plural segment.** Snapshots live at `/api/projects/{slug}/managements/{mid}/snapshots[...]` — consistent with the M4a fix that made the whole management HTTP surface plural (`managements`) so the M3 dashboard grid's `${kind}s` URLs resolve.
- **Verbs:** `POST .../snapshots` (create, 201), `POST .../snapshots/{sid}/restore` (200), `DELETE .../snapshots/{sid}` (204), `PATCH .../snapshots/{sid}` `{protected}` (200). Create/restore take `runtime` (the service enforces the stopped-guard); delete/protect do not (the service needs no `is_running`).
- **Error mapping mirrors the existing management routes exactly:** `ProjectNotFoundError`→404, `MgmtNotFoundError`→404 (covers unknown VM *and* unknown snapshot id, since `_find_snapshot` raises it), `MgmtStateError`→409 (running / has-children / protected), `MgmtError`→400.
- **No new read endpoint.** `list_mvms` / `get_mvm` already return `mvm_status(...)`, which includes `current_parent` and `snapshots`. The UI reads the tree from the data it already fetches.
- **UI is additive, no unit tests (vanilla JS).** A nested `<ul class="list">` of snapshots inside each VM row, reusing existing idioms (`textContent`, the local `mk` button helper, `confirm`/`alert`). Snapshot + Restore are shown only when the VM is **stopped** (the service rejects them while running); Protect/Delete are always shown (stopped-agnostic). The current active's parent is marked `●`, protected snapshots `🔒`. Verified via the gated test + a manual smoke (matching how the M4a UI panel was verified).
- **Gated test proves the real design, not a mock.** Uses `QemuRuntime` + real `qemu-img info --backing-chain` to confirm relative bare-filename backing and chain shape, boots the post-snapshot overlay under tcg (qemu actually opens `active → b → a → base`), then restores to `a` and confirms the active chain rewires while branch `b` stays valid (`qemu-img check`).

## File Structure (M4b-2)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/app.py` | (modify) `CreateSnapshot`/`ProtectSnapshot` models + 4 snapshot routes |
| `junior_sysadmin/static/app.js` | (modify) `snapApi` + nested snapshot list & Snapshot button in `refreshMvms` |
| `tests/test_app_snapshots.py` | (create) route tests via `FakeRuntime` (create/restore/delete/protect/guards) |
| `tests/test_management_snapshot_qemu.py` | (create) gated real-QEMU chain/boot/restore test |

---

## Task 1: Snapshot + restore routes

**Files:**
- Modify: `junior_sysadmin/app.py`
- Test: `tests/test_app_snapshots.py`

- [ ] **Step 1: Write the failing test (`tests/test_app_snapshots.py`)**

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
    iso = tmp_path / "x.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    mid = client.post("/api/projects/corp-lab/managements",
                      json={"name": "dc01", "install_iso": str(iso)}).json()["id"]
    return client, rt, mid


def _snap(client, mid, label):
    return client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots",
                       json={"label": label})


def test_create_snapshot_sets_current_parent(ctx):
    client, rt, mid = ctx
    r = _snap(client, mid, "clean")
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["parent"] is None
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert m["current_parent"] == sid
    assert [s["id"] for s in m["snapshots"]] == [sid]


def test_restore_branches(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    r = client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    assert r.status_code == 200 and r.json()["current_parent"] == a
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert {s["id"] for s in m["snapshots"]} == {a, b}


def test_snapshot_requires_stopped(ctx):
    client, rt, mid = ctx
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    assert _snap(client, mid, "x").status_code == 409


def test_restore_unknown_snapshot_404(ctx):
    client, rt, mid = ctx
    r = client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/snp_x/restore")
    assert r.status_code == 404


def test_snapshot_missing_project_404(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/nope/managements/m/snapshots", json={"label": "a"})
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_app_snapshots.py -v`
Expected: FAIL — snapshot routes return 404/405 (routes don't exist yet).

- [ ] **Step 3: Add the Pydantic model + routes in `junior_sysadmin/app.py`**

Immediately after the `class StopMvm(BaseModel):` block (near the other `Mvm` models), add:

```python
class CreateSnapshot(BaseModel):
    label: str
    description: str = ""


class ProtectSnapshot(BaseModel):
    protected: bool
```

Immediately after the `stop_mvm` route (the `@app.post("/api/projects/{slug}/managements/{mid}/stop")` handler) and before the `@app.get("/")` route, add:

```python
    @app.post("/api/projects/{slug}/managements/{mid}/snapshots", status_code=201)
    def create_snapshot(slug: str, mid: str, body: CreateSnapshot) -> dict:
        try:
            s = management.snapshot_mvm(config.workspace_root, slug, mid, index,
                                        runtime, label=body.label,
                                        description=body.description)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")
        except management.MgmtStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except management.MgmtError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return s.to_dict()

    @app.post("/api/projects/{slug}/managements/{mid}/snapshots/{sid}/restore")
    def restore_snapshot(slug: str, mid: str, sid: str) -> dict:
        try:
            m = management.restore_mvm(config.workspace_root, slug, mid, index,
                                       runtime, sid)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="snapshot or VM not found")
        except management.MgmtStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return m.to_dict()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_app_snapshots.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (was 264; expect 269).

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_snapshots.py
git commit -m "feat: snapshot + restore routes for management VMs

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: Delete + protect routes

**Files:**
- Modify: `junior_sysadmin/app.py`
- Test: `tests/test_app_snapshots.py`

- [ ] **Step 1: Write the failing test (append to `tests/test_app_snapshots.py`)**

```python
def test_delete_leaf_snapshot(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}")
    assert r.status_code == 204
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert [s["id"] for s in m["snapshots"]] == [a]


def test_delete_snapshot_with_children_409(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    _snap(client, mid, "b")            # child of a; current_parent advances to b
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}")
    assert r.status_code == 409


def test_protect_blocks_delete_then_unprotect_allows(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    r = client.patch(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}",
                     json={"protected": True})
    assert r.status_code == 200 and r.json()["protected"] is True
    assert client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}").status_code == 409
    client.patch(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}",
                 json={"protected": False})
    assert client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}").status_code == 204


def test_delete_unknown_snapshot_404(ctx):
    client, rt, mid = ctx
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/snp_x")
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_app_snapshots.py -v`
Expected: FAIL — delete/patch snapshot routes return 404/405 (don't exist yet).

- [ ] **Step 3: Add the routes in `junior_sysadmin/app.py`**

Immediately after the `restore_snapshot` route added in Task 1, add:

```python
    @app.delete("/api/projects/{slug}/managements/{mid}/snapshots/{sid}",
                status_code=204)
    def remove_snapshot(slug: str, mid: str, sid: str) -> None:
        try:
            management.delete_snapshot(config.workspace_root, slug, mid, index, sid)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="snapshot or VM not found")
        except management.MgmtStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @app.patch("/api/projects/{slug}/managements/{mid}/snapshots/{sid}")
    def protect_snapshot(slug: str, mid: str, sid: str,
                         body: ProtectSnapshot) -> dict:
        try:
            s = management.set_snapshot_protected(config.workspace_root, slug, mid,
                                                  index, sid, body.protected)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="snapshot or VM not found")
        return s.to_dict()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_app_snapshots.py -v`
Expected: PASS (9 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (expect 273).

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_snapshots.py
git commit -m "feat: delete + protect snapshot routes for management VMs

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: UI — snapshot tree in the management-VM panel

Render each VM's snapshots as a nested list with per-snapshot actions, plus a Snapshot button. Vanilla JS, no build step; no automated test (verified by the gated/manual smoke in Task 4 and by the route tests). Reuse existing idioms exactly: `textContent` for all server strings, the local `mk(text, fn)` helper already defined inside `refreshMvms`, `confirm`/`alert` for destructive ops.

**Files:**
- Modify: `junior_sysadmin/static/app.js`

- [ ] **Step 1: Add the `snapApi` object**

In `junior_sysadmin/static/app.js`, immediately after the `mvmApi = { ... };` object (the block ending at the line `remove: (slug, mid) => fetch(\`/api/projects/${slug}/managements/${mid}\`, { method: "DELETE" }),` and its closing `};`), add:

```javascript
const snapApi = {
  create: (slug, mid, label) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label }),
    }),
  restore: (slug, mid, sid) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}/restore`, { method: "POST" }),
  remove: (slug, mid, sid) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}`, { method: "DELETE" }),
  protect: (slug, mid, sid, prot) =>
    fetch(`/api/projects/${slug}/managements/${mid}/snapshots/${sid}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ protected: prot }),
    }),
};
```

- [ ] **Step 2: Add the Snapshot button + nested snapshot list in `refreshMvms`**

In `refreshMvms`, the per-VM loop currently ends each iteration with:

```javascript
    li.append(label, actions);
    ul.append(li);
```

Replace those two lines with:

```javascript
    if (!m.running) {
      actions.append(mk("Snapshot", async () => {
        const lbl = prompt("Snapshot label?");
        if (!lbl) return;
        const r = await snapApi.create(selectedSlug, m.id, lbl);
        if (!r.ok) alert((await r.json()).detail);
        refreshMvms();
      }));
    }
    li.append(label, actions);
    if (m.snapshots && m.snapshots.length) {
      const snaps = document.createElement("ul");
      snaps.className = "list";
      for (const s of m.snapshots) {
        const sli = document.createElement("li");
        const slabel = document.createElement("span");
        const marks = (s.id === m.current_parent ? " ●" : "") + (s.protected ? " 🔒" : "");
        slabel.textContent = `${s.label}${marks}`;
        const sact = document.createElement("span");
        if (!m.running) {
          sact.append(mk("Restore", async () => {
            if (confirm(`Restore ${m.name} to '${s.label}'? Current changes are discarded.`)) {
              const r = await snapApi.restore(selectedSlug, m.id, s.id);
              if (!r.ok) alert((await r.json()).detail);
              refreshMvms();
            }
          }));
        }
        sact.append(mk(s.protected ? "Unprotect" : "Protect", async () => {
          await snapApi.protect(selectedSlug, m.id, s.id, !s.protected);
          refreshMvms();
        }));
        sact.append(mk("Delete", async () => {
          const r = await snapApi.remove(selectedSlug, m.id, s.id);
          if (!r.ok) alert((await r.json()).detail);
          refreshMvms();
        }));
        sli.append(slabel, sact);
        snaps.append(sli);
      }
      li.append(snaps);
    }
    ul.append(li);
```

- [ ] **Step 3: Run the full suite (no JS tests; confirm nothing else broke)**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (still 273 — UI change adds no Python tests).

- [ ] **Step 4: Commit**

```bash
git add junior_sysadmin/static/app.js
git commit -m "feat: snapshot tree UI in the management-VM panel

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: Gated real-QEMU snapshot test + manual smoke

**Files:**
- Create: `tests/test_management_snapshot_qemu.py`

- [ ] **Step 1: Write the gated test (`tests/test_management_snapshot_qemu.py`)**

```python
"""Real-QEMU snapshot smoke test. Skipped when qemu is absent. Proves the flat
overlay-tree design with real qemu-img: a snapshot freezes the active disk into a
read-only file and a new overlay backs it with a RELATIVE filename, qemu boots the
overlay chain, and restore rewires the active overlay onto an older snapshot while
the other branch stays a valid standalone image."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.runtime import QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def _chain(disk):
    out = subprocess.run(["qemu-img", "info", "--backing-chain",
                          "--output=json", str(disk)],
                         check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def test_snapshot_chain_boots_and_restore_rewires(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    root = workspace / "projects" / "demo"
    m = management.create_mvm(workspace, "demo", "dc01", idx, rt, disk_size_gb=1)

    a = management.snapshot_mvm(workspace, "demo", m.id, idx, rt, label="a")
    b = management.snapshot_mvm(workspace, "demo", m.id, idx, rt, label="b")

    # real qemu-img: active -> b -> a -> (base), with RELATIVE bare-filename backing
    chain = _chain(root / m.active_disk)
    assert [Path(e["filename"]).name for e in chain] == \
        ["active.qcow2", f"{b.id}.qcow2", f"{a.id}.qcow2"]
    assert chain[0]["backing-filename"] == f"{b.id}.qcow2"   # relative, portable

    # qemu actually opens the overlay chain (boot under tcg, headless)
    root2, lab, ms = management._load(workspace, "demo")
    ms[0].qemu.extra_args = ["-accel", "tcg"]
    management._save(root2, lab, ms)
    management.start_mvm(workspace, "demo", m.id, idx, rt)
    try:
        qmp = sessions.qmp_path(root, m.id)
        assert _wait(lambda: qmp.exists())
        assert sessions.reconcile(root, m.id, rt) == sessions.RunStatus.RUNNING
    finally:
        management.stop_mvm(workspace, "demo", m.id, idx, rt, force=True)
    assert _wait(lambda: sessions.reconcile(root, m.id, rt) == sessions.RunStatus.STOPPED)

    # restore to A: active now backs A only; branch B stays a valid image
    management.restore_mvm(workspace, "demo", m.id, idx, rt, a.id)
    chain = _chain(root / m.active_disk)
    assert [Path(e["filename"]).name for e in chain] == \
        ["active.qcow2", f"{a.id}.qcow2"]
    subprocess.run(["qemu-img", "check", str(root / b.disk)],
                   check=True, capture_output=True)
```

- [ ] **Step 2: Run the gated test**

Run: `.venv/bin/python -m pytest tests/test_management_snapshot_qemu.py -v`
Expected: PASS (1 passed). If qemu rejects the overlay chain, capture the `<lab>/run/<vm_id>.log` and report.

- [ ] **Step 3: Manual smoke (drive the API the UI uses)**

```bash
cd /home/trojo/fishtank/junior_sysadmin
JR_WORKSPACE=/tmp/js_m4b_ws JR_DB=/tmp/js_m4b.db JR_PORT=8808 .venv/bin/python -m junior_sysadmin &
SRV=$!; sleep 2
curl -s -X POST localhost:8808/api/projects -H 'content-type: application/json' -d '{"name":"Demo"}' >/dev/null
MID=$(curl -s -X POST localhost:8808/api/projects/demo/managements -H 'content-type: application/json' -d '{"name":"dc01","disk_size_gb":1}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
echo "--- snapshot a ---"; A=$(curl -s -X POST localhost:8808/api/projects/demo/managements/$MID/snapshots -H 'content-type: application/json' -d '{"label":"a"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])'); echo "$A"
echo "--- snapshot b ---"; curl -s -X POST localhost:8808/api/projects/demo/managements/$MID/snapshots -H 'content-type: application/json' -d '{"label":"b"}' >/dev/null
echo "--- VM shows current_parent + 2 snapshots ---"; curl -s localhost:8808/api/projects/demo/managements/$MID | python3 -c 'import sys,json;m=json.load(sys.stdin);print("current_parent",m["current_parent"]);print("snaps",[s["label"] for s in m["snapshots"]])'
echo "--- restore to a ---"; curl -s -X POST localhost:8808/api/projects/demo/managements/$MID/snapshots/$A/restore | python3 -c 'import sys,json;print("current_parent",json.load(sys.stdin)["current_parent"])'
echo "--- delete current-parent a -> 409 ---"; curl -s -o /dev/null -w "HTTP %{http_code}\n" -X DELETE localhost:8808/api/projects/demo/managements/$MID/snapshots/$A
echo "--- files on disk ---"; ls -la /tmp/js_m4b_ws/projects/demo/management/dc01/
kill $SRV 2>/dev/null; pkill -f "junior:" 2>/dev/null
rm -rf /tmp/js_m4b_ws /tmp/js_m4b.db
```
Expected: snapshot a/b created; VM reports `current_parent` = b and snapshots `['a','b']`; restore sets `current_parent` = a; deleting a (now the active's parent) returns HTTP 409; the `management/dc01/` dir holds `active.qcow2` + two `<snp_*>.qcow2`. Then open `http://localhost:8808/`, select the project, and confirm the snapshot list renders under the VM with Restore/Protect/Delete + a Snapshot button. Clean up.

- [ ] **Step 4: Run the full suite + confirm no leaked qemu**

Run: `.venv/bin/python -m pytest -q`
Then: `pgrep -af "qemu-system" | grep -i junior || echo "no live junior qemu"`
Expected: all green (expect 274); no leaked qemu.

- [ ] **Step 5: Commit**

```bash
git add tests/test_management_snapshot_qemu.py
git commit -m "test: gated real-QEMU snapshot chain/boot/restore test

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Full suite (incl. gated real-QEMU)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass (~274).

- [ ] **Clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

| Requirement | Task(s) |
|---|---|
| `POST .../snapshots` (take snapshot) | Task 1 (`create_snapshot`, 201) |
| `POST .../snapshots/{sid}/restore` (restore/branch) | Task 1 (`restore_snapshot`, 200) |
| `DELETE .../snapshots/{sid}` (leaves-only delete) | Task 2 (`remove_snapshot`, 204) |
| `PATCH .../snapshots/{sid}` (protect toggle) | Task 2 (`protect_snapshot`, 200) |
| Error mapping NotFound→404 / State→409 / Mgmt→400 | Tasks 1–2 (mirrors existing mgmt routes) |
| Snapshot tree exposed to UI | Already via `mvm_status` in `list_mvms`/`get_mvm` |
| UI: take / restore / delete / protect + tree markers | Task 3 (`snapApi`, nested list, `●`/`🔒`) |
| Real-QEMU verification (relative backing, boot, restore branch) | Task 4 (`qemu-img` chain + tcg boot) |

**Deliberately out of scope (whole M4b):** live/RAM snapshots; recursive subtree delete; a dedicated snapshot-tree visualization beyond the flat indented list.
