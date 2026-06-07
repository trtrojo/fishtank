# M3 — Lab Control Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A command-and-control panel over a project's VMs: a grid of tiles (one per slot / golden builder), each showing a live screen, name, and status; click a tile to focus it for full keyboard/mouse control + a power control bar; multi-select tiles for bulk power. Built on a small generic QMP **power channel** (shutdown / reboot / force-off / pause / resume / Ctrl+Alt+Del), a `/vms` aggregation endpoint, and a bulk-power endpoint — reusing the M1b console multiplexer (screenshots for unfocused tiles, the WebSocket stream for the focused VM).

**Architecture:** A kind-agnostic `power.py` operates on any VM's runtime session (the run file) by `vm_id`: QMP `system_powerdown`/`system_reset`/`stop`/`cont`/`send-key`, and process terminate for force-off. `start` stays kind-specific (golden builder vs slot) in the existing services. A `/api/projects/{slug}/vms` endpoint aggregates draft-golden builders + slots into one list. A `/api/projects/{slug}/power` endpoint applies one action to N VMs (per-VM results; per-kind `start` dispatch). The control panel UI assembles existing primitives: tiles poll the M1b screenshot route; the focused tile opens the M1b `VNCViewer` (full WS console + input); the control bar and bulk bar call the power endpoint. Power actions honor the runtime/recovery rules (verified owned process, never touch persistent disks, emit events, confirm destructive ones).

**Tech Stack:** Python 3.12 stdlib; reuses M0–M2 (`sessions`, `runtime`, `goldens`, `slots`, `console`, `app`). **No new dependencies.** QEMU 8.2 for the gated power test.

---

## Spec references

Implements **M3** (`PLAN.md` *Lab Control Panel (UI)*):

> A grid/wall of all VMs in the project… Focus a tile for full-size keyboard/mouse control plus a control bar… unfocused tiles render cheap periodic screenshots; only the focused VM uses the full WebSocket stream… Input (VNC): keyboard, mouse, key macros, a dedicated Ctrl+Alt+Del button (send-key path)… Power (QMP): start, graceful shutdown (system_powerdown), reset / hard reboot (system_reset), force off (quit / terminate the owned process), optional pause/resume (stop/cont)… Multi-select for bulk power… Input stays single-focus.

### Design decisions baked into this plan

- **`reboot` ≠ slot `reset`.** The control-panel "reset / hard reboot" is QMP `system_reset` (reboots the running guest). To avoid colliding with *slot* reset (rebuild the overlay disk), the power action is named **`reboot`**.
- **Power channel is kind-agnostic.** `power.power_action(lab_root, vm_id, runtime, action)` works for any running VM (golden builder, slot, future management VM) — it only needs the run file. `start` is *not* in the channel (it's a kind-specific app launch); the bulk endpoint dispatches `start` to `goldens.start_builder` / `slots.start_slot`.
- **Force-off closes the console.** `off` terminates the owned process + cleans run files; the endpoint then calls `console.close(vm_id)`. Graceful `shutdown` leaves the VM running (guest shutting down) — reconcile cleans up later.
- **Per-VM results, never wholesale failure.** Bulk power collects `{id, ok, error?}` per VM so one failure doesn't abort the batch.
- **Input single-focus** (PLAN): only the focused tile instantiates a `VNCViewer` (keyboard/mouse). Unfocused tiles are screenshot-only. Bulk input is limited to **Ctrl+Alt+Del** (a deliberate, safe key macro) — no broadcast typing.
- **Scale via screenshots.** Unfocused tiles poll the M1b `/console/screenshot` route on an interval; only the focused VM opens the WS stream. A wall of many VMs is many cheap JPEGs, one live feed.
- **Reuse, don't rebuild.** No new console/runtime machinery — M3 is a power channel + two endpoints + a UI that wires existing routes together.

## File Structure (M3)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/power.py` | generic QMP/process power channel (`power_action`, `ACTIONS`, `PowerError`/`PowerNotRunningError`) |
| `junior_sysadmin/app.py` | (modify) `GET /vms` aggregation + `POST /power` bulk endpoint |
| `junior_sysadmin/static/*` | (modify) control-panel grid view (tiles, focus, control bar, multi-select bulk bar) |
| `tests/fakes.py` | (modify) record QMP `arguments` (for send-key assertions) |
| `tests/test_*.py` | power-channel + endpoint unit tests + a gated real-QEMU power test |

---

## Task 1: Power channel

A generic per-VM QMP/process power channel, plus FakeRuntime QMP-argument recording (for send-key).

**Files:**
- Modify: `tests/fakes.py` (record QMP arguments)
- Create: `junior_sysadmin/power.py`
- Test: `tests/test_power.py`

- [ ] **Step 1: Record QMP arguments in `FakeRuntime`**

In `tests/fakes.py`, `FakeRuntime.__init__`, add (next to `self.qmp_calls`):

```python
        self.qmp_commands: list[dict] = []   # {qmp, command, arguments}
```

In `FakeRuntime.qmp_execute`, after the existing `self.qmp_calls.append(...)` line, add:

```python
        self.qmp_commands.append(
            {"qmp": str(qmp_path), "command": command, "arguments": arguments})
```

(Leave `qmp_calls` as-is — existing tests unpack it as 2-tuples.)

- [ ] **Step 2: Write the failing test**

```python
# tests/test_power.py
import pytest

from junior_sysadmin import power, sessions
from junior_sysadmin.runtime import LaunchSpec
from tests.fakes import FakeRuntime


def _running(tmp_path, rt, vm_id="slt_01"):
    spec = LaunchSpec(name=f"junior:{vm_id}", disk="/d.qcow2",
                      vnc_display=0, qmp_path="")
    return sessions.start_session(tmp_path, vm_id, spec, rt)


def test_shutdown_sends_system_powerdown(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "shutdown")
    assert any(c["command"] == "system_powerdown" for c in rt.qmp_commands)


def test_reboot_sends_system_reset(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "reboot")
    assert any(c["command"] == "system_reset" for c in rt.qmp_commands)


def test_pause_resume(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "pause")
    power.power_action(tmp_path, "slt_01", rt, "resume")
    cmds = [c["command"] for c in rt.qmp_commands]
    assert cmds == ["stop", "cont"]


def test_cad_sends_send_key_ctrl_alt_delete(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "cad")
    sk = [c for c in rt.qmp_commands if c["command"] == "send-key"]
    assert sk, "send-key not issued"
    data = [k["data"] for k in sk[0]["arguments"]["keys"]]
    assert data == ["ctrl", "alt", "delete"]


def test_off_terminates_and_cleans(tmp_path):
    rt = FakeRuntime(); sess = _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "off")
    assert (sess["pid"], True) in rt.terminated
    assert sessions.read_session(tmp_path, "slt_01") is None   # run file cleaned


def test_unknown_action_raises(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    with pytest.raises(power.PowerError):
        power.power_action(tmp_path, "slt_01", rt, "explode")


def test_action_on_stopped_vm_raises(tmp_path):
    rt = FakeRuntime()  # nothing started
    with pytest.raises(power.PowerNotRunningError):
        power.power_action(tmp_path, "slt_01", rt, "shutdown")
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_power.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.power'`

- [ ] **Step 4: Write minimal implementation**

```python
# junior_sysadmin/power.py
"""Generic per-VM power channel (QMP + process), kind-agnostic.

Operates on any running VM's runtime session (run file) by vm_id:
shutdown/reboot/pause/resume via QMP, force-off via process terminate, and
Ctrl+Alt+Del via QMP send-key. 'start' is kind-specific (golden builder vs slot)
and lives in those services, not here.
"""

from __future__ import annotations

from pathlib import Path

from . import sessions
from .runtime import Runtime


class PowerError(Exception):
    pass


class PowerNotRunningError(PowerError):
    pass


# action -> QMP command (off and cad are handled specially)
_QMP = {
    "shutdown": "system_powerdown",
    "reboot": "system_reset",
    "pause": "stop",
    "resume": "cont",
}
ACTIONS = ("shutdown", "reboot", "pause", "resume", "off", "cad")

_CAD_KEYS = [
    {"type": "qcode", "data": "ctrl"},
    {"type": "qcode", "data": "alt"},
    {"type": "qcode", "data": "delete"},
]


def power_action(lab_root: Path, vm_id: str, runtime: Runtime,
                 action: str) -> None:
    """Apply a power action to a running VM. Raises PowerError on an unknown
    action, PowerNotRunningError if the VM isn't running."""
    if action not in ACTIONS:
        raise PowerError(f"unknown power action {action!r}")
    if not sessions.is_running(lab_root, vm_id, runtime):
        raise PowerNotRunningError(vm_id)
    s = sessions.read_session(lab_root, vm_id)
    if s is None:                       # raced with a stop between the checks
        raise PowerNotRunningError(vm_id)

    if action == "off":
        runtime.terminate(s["pid"], force=True)
        sessions.cleanup_session(lab_root, vm_id)
        return
    qmp = Path(s["qmp"])
    if action == "cad":
        runtime.qmp_execute(qmp, "send-key", {"keys": _CAD_KEYS})
        return
    runtime.qmp_execute(qmp, _QMP[action])
```

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_power.py -v`
Expected: PASS (7 passed)

- [ ] **Step 6: Run full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (existing qmp_calls tests unaffected).

- [ ] **Step 7: Commit**

```bash
git add junior_sysadmin/power.py tests/fakes.py tests/test_power.py
git commit -m "feat: generic QMP/process power channel (shutdown/reboot/pause/resume/off/cad)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: `/vms` aggregation endpoint

One list of all the project's VMs (draft-golden builders + slots) for the grid.

**Files:**
- Modify: `junior_sysadmin/app.py`
- Test: `tests/test_app_vms.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_app_vms.py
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
    iso = tmp_path / "winxp.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, gid


def test_vms_lists_draft_golden_builder(ctx):
    client, rt, gid = ctx
    r = client.get("/api/projects/corp-lab/vms")
    assert r.status_code == 200
    vms = r.json()
    g = [v for v in vms if v["kind"] == "golden"]
    assert len(g) == 1
    assert g[0]["id"] == gid and g[0]["name"] == "WinXP"
    assert g[0]["running"] is False


def test_vms_includes_slots_and_running_state(ctx):
    client, rt, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    client.post(f"/api/projects/corp-lab/slots/{sid}/start")
    vms = client.get("/api/projects/corp-lab/vms").json()
    # the finalized golden has no builder -> not a VM; the slot is present + running
    assert [v["kind"] for v in vms] == ["slot"]
    slot = vms[0]
    assert slot["id"] == sid and slot["running"] is True
    assert slot["vnc_port"] >= 5901


def test_vms_missing_project_404(ctx):
    client, rt, gid = ctx
    assert client.get("/api/projects/nope/vms").status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_app_vms.py -v`
Expected: FAIL — 404 (route doesn't exist).

- [ ] **Step 3: Add the route in `junior_sysadmin/app.py`**

Insert before the `@app.get("/")` route:

```python
    @app.get("/api/projects/{slug}/vms")
    def list_vms(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        lab = read_lab(config.workspace_root / "projects" / slug)
        vms: list[dict] = []
        for d in lab.goldens:
            if not d.get("builder"):          # only draft builders are runnable VMs
                continue
            st = goldens.golden_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "golden", "id": d["id"], "name": st["name"],
                        "state": st["state"], "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port")})
        for d in lab.slots:
            st = slots.slot_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "slot", "id": d["id"], "name": st["name"],
                        "state": st["state"], "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port")})
        return vms
```

(`goldens`, `slots`, `projects`, `read_lab` are already imported in app.py.)

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_app_vms.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_vms.py
git commit -m "feat: /vms aggregation endpoint (golden builders + slots)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Bulk power endpoint

Apply one power action to N VMs, with per-VM results and per-kind `start` dispatch.

**Files:**
- Modify: `junior_sysadmin/app.py`
- Test: `tests/test_app_power.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_app_power.py
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeRuntime, FakeVNCClient


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    console = ConsoleManager(client_factory=FakeVNCClient)
    iso = tmp_path / "winxp.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, console, gid


def _two_running_slots(client, gid):
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    ids = []
    for name in ("ws01", "ws02"):
        sid = client.post("/api/projects/corp-lab/slots",
                          json={"name": name, "hostname": name.upper(),
                                "golden_id": gid}).json()["id"]
        client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
        client.post(f"/api/projects/corp-lab/slots/{sid}/start")
        ids.append(sid)
    return ids


def test_bulk_reboot_two_slots(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "reboot",
                          "vms": [{"id": i, "kind": "slot"} for i in ids]})
    assert r.status_code == 200
    assert all(x["ok"] for x in r.json()["results"])
    assert [c["command"] for c in rt.qmp_commands].count("system_reset") == 2


def test_bulk_start_dispatches_per_kind(ctx):
    client, rt, console, gid = ctx
    # start a golden builder via bulk power
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "start",
                          "vms": [{"id": gid, "kind": "golden"}]})
    assert r.json()["results"][0]["ok"] is True
    assert client.get(f"/api/projects/corp-lab/goldens/{gid}").json()["running"] is True


def test_bulk_off_closes_console(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    client.get(f"/api/projects/corp-lab/slots/{ids[0]}/console")  # open a console
    assert console.get(ids[0]) is not None
    client.post("/api/projects/corp-lab/power",
                json={"action": "off", "vms": [{"id": ids[0], "kind": "slot"}]})
    assert console.get(ids[0]) is None


def test_bulk_partial_failure_reports_per_vm(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "shutdown",
                          "vms": [{"id": ids[0], "kind": "slot"},
                                  {"id": "slt_missing", "kind": "slot"}]})
    res = {x["id"]: x for x in r.json()["results"]}
    assert res[ids[0]]["ok"] is True
    assert res["slt_missing"]["ok"] is False  # not running -> per-vm error, batch ok


def test_bulk_unknown_action_400(ctx):
    client, rt, console, gid = ctx
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "explode", "vms": []})
    assert r.status_code == 400


def test_power_missing_project_404(ctx):
    client, rt, console, gid = ctx
    r = client.post("/api/projects/nope/power",
                    json={"action": "shutdown", "vms": []})
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_app_power.py -v`
Expected: FAIL — 404/405 (route doesn't exist).

- [ ] **Step 3: Add the endpoint in `junior_sysadmin/app.py`**

Add `from . import goldens, power, projects, slots` (add `power` to the existing import line). Add a Pydantic model near the others:

```python
class PowerRequest(BaseModel):
    action: str
    vms: list[dict]          # [{"id": str, "kind": "golden"|"slot"}]
```

Insert the route before `@app.get("/")`:

```python
    @app.post("/api/projects/{slug}/power")
    def bulk_power(slug: str, body: PowerRequest) -> dict:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        if body.action != "start" and body.action not in power.ACTIONS:
            raise HTTPException(status_code=400,
                                detail=f"unknown power action {body.action!r}")
        root = config.workspace_root / "projects" / slug
        results = []
        for vm in body.vms:
            vid = vm.get("id")
            kind = vm.get("kind")
            try:
                if body.action == "start":
                    if kind == "golden":
                        goldens.start_builder(config.workspace_root, slug, vid,
                                              index, runtime)
                    elif kind == "slot":
                        slots.start_slot(config.workspace_root, slug, vid,
                                         index, runtime)
                    else:
                        raise ValueError(f"cannot start kind {kind!r}")
                else:
                    power.power_action(root, vid, runtime, body.action)
                    if body.action == "off":
                        console.close(vid)
                results.append({"id": vid, "ok": True})
            except Exception as exc:
                results.append({"id": vid, "ok": False, "error": str(exc)})
        return {"results": results}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_app_power.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_power.py
git commit -m "feat: bulk power endpoint (N VMs, per-vm results, per-kind start)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: Control panel UI

A control-panel view: a grid of VM tiles (screenshot per running VM, name, kind, state, status, a select checkbox), a focused-VM console + power control bar, and a multi-select bulk-power bar.

**Files:**
- Modify: `junior_sysadmin/static/index.html`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/style.css`

- [ ] **Step 1: Add the control-panel section to `static/index.html`**

After the slots panel and before the console panel, add:

```html
      <section class="panel" id="panel-section">
        <h2 id="panel-title">Control Panel</h2>
        <p id="panel-hint" class="muted">Select a project to view its VMs.</p>
        <div id="bulk-bar" class="bulk-bar hidden">
          <span id="bulk-count">0 selected</span>
          <button data-bulk="start" type="button">Start</button>
          <button data-bulk="shutdown" type="button">Shutdown</button>
          <button data-bulk="reboot" type="button">Reboot</button>
          <button data-bulk="cad" type="button">Ctrl+Alt+Del</button>
          <button data-bulk="off" type="button" class="danger">Force off</button>
        </div>
        <div id="vm-grid" class="vm-grid"></div>
      </section>
```

- [ ] **Step 2: Add the control-panel logic to `static/app.js`**

Append this. It reuses `openConsole(slug, kind, id, name)` (from M2b) for the focused console and the screenshot route for tiles. The selection set drives the bulk bar.

```javascript
// --- control panel ---
const vmApi = {
  list: (slug) => fetch(`/api/projects/${slug}/vms`).then((r) => r.json()),
  power: (slug, action, vms) =>
    fetch(`/api/projects/${slug}/power`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, vms }),
    }).then((r) => r.json()),
};

const selectedVms = new Map();   // id -> {id, kind}
let panelTimer = null;

function _bulkBar() {
  const bar = document.getElementById("bulk-bar");
  document.getElementById("bulk-count").textContent = `${selectedVms.size} selected`;
  bar.classList.toggle("hidden", selectedVms.size === 0);
}

async function refreshPanel() {
  if (!selectedSlug) return;
  const vms = await vmApi.list(selectedSlug);
  const grid = document.getElementById("vm-grid");
  grid.innerHTML = "";
  for (const vm of vms) {
    const tile = document.createElement("div");
    tile.className = "vm-tile";

    const head = document.createElement("div");
    head.className = "vm-tile-head";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = selectedVms.has(vm.id);
    cb.onchange = () => {
      if (cb.checked) selectedVms.set(vm.id, { id: vm.id, kind: vm.kind });
      else selectedVms.delete(vm.id);
      _bulkBar();
    };
    const label = document.createElement("span");
    label.textContent = `${vm.name} [${vm.kind}/${vm.state}]${vm.running ? " ●" : " ○"}`;
    head.append(cb, label);

    const screen = document.createElement("div");
    screen.className = "vm-screen";
    if (vm.running) {
      const img = document.createElement("img");
      img.alt = vm.name;
      img.src = `/api/projects/${selectedSlug}/${vm.kind}s/${vm.id}/console/screenshot?t=${Date.now()}`;
      img.onclick = () => focusVm(vm);
      screen.append(img);
    } else {
      screen.textContent = "(not running)";
    }

    tile.append(head, screen);
    grid.append(tile);
  }
  _bulkBar();
}

function focusVm(vm) {
  // Reuse the M2b console viewer for the focused VM (full WS + input + control bar).
  openConsole(selectedSlug, `${vm.kind}s`, vm.id, vm.name);
  renderControlBar(vm);
}

function renderControlBar(vm) {
  // A per-VM power control bar appended under the console panel.
  let bar = document.getElementById("focus-control-bar");
  if (bar) bar.remove();
  bar = document.createElement("div");
  bar.id = "focus-control-bar";
  bar.className = "bulk-bar";
  const mk = (label, action, danger) => {
    const b = document.createElement("button");
    b.textContent = label;
    if (danger) b.className = "danger";
    b.onclick = async () => {
      if (danger && !confirm(`${label} ${vm.name}?`)) return;
      await vmApi.power(selectedSlug, action, [{ id: vm.id, kind: vm.kind }]);
      refreshPanel();
    };
    return b;
  };
  bar.append(
    mk("Shutdown", "shutdown"), mk("Reboot", "reboot"),
    mk("Pause", "pause"), mk("Resume", "resume"),
    mk("Ctrl+Alt+Del", "cad"), mk("Force off", "off", true),
  );
  document.getElementById("console-panel").append(bar);
}

document.getElementById("bulk-bar").addEventListener("click", async (ev) => {
  const action = ev.target.dataset.bulk;
  if (!action) return;
  if ((action === "off") && !confirm(`Force off ${selectedVms.size} VM(s)?`)) return;
  const vms = [...selectedVms.values()];
  await vmApi.power(selectedSlug, action, vms);
  refreshPanel();
});

function startPanel(slug) {
  document.getElementById("panel-title").textContent = `Control Panel — ${slug}`;
  document.getElementById("panel-hint").classList.add("hidden");
  selectedVms.clear();
  refreshPanel();
  if (panelTimer) clearInterval(panelTimer);
  panelTimer = setInterval(refreshPanel, 3000);   // refresh tiles + screenshots
}
```

Then wire `startPanel(slug)` into `selectProject` (call it after `refreshSlots()`), and call `refreshPanel()` from the Refresh button handler.

- [ ] **Step 3: Add CSS to `static/style.css`**

```css
.vm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
           gap: 0.6rem; margin-top: 0.5rem; }
.vm-tile { border: 1px solid #8884; border-radius: 4px; overflow: hidden; }
.vm-tile-head { display: flex; align-items: center; gap: 0.4rem; padding: 0.3rem 0.5rem;
                font-size: 0.85rem; background: #8881; }
.vm-screen { height: 150px; background: #000; display: flex; align-items: center;
             justify-content: center; color: #888; font-size: 0.8rem; }
.vm-screen img { width: 100%; height: 100%; object-fit: contain; cursor: pointer; }
.bulk-bar { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap;
            padding: 0.4rem 0; }
.bulk-bar .danger { color: #fff; background: #a33; border-color: #c44; }
```

- [ ] **Step 4: Manual verification (real QEMU control panel)**

Drive two real slots and confirm the panel endpoints work end to end:

```bash
cd /home/trojo/fishtank/junior_sysadmin
printf 'dummy' > /tmp/js_m3.iso
JR_WORKSPACE=/tmp/js_m3_ws JR_DB=/tmp/js_m3.db JR_PORT=8805 .venv/bin/python -m junior_sysadmin &
SRV=$!; sleep 2
curl -s -X POST localhost:8805/api/projects -H 'content-type: application/json' -d '{"name":"Demo"}' >/dev/null
GID=$(curl -s -X POST localhost:8805/api/projects/demo/goldens -H 'content-type: application/json' -d '{"name":"WinXP","install_iso":"/tmp/js_m3.iso","disk_size_gb":1}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST localhost:8805/api/projects/demo/goldens/$GID/finalize -H 'content-type: application/json' -d '{"confirm_generalized":true}' >/dev/null
for n in ws01 ws02; do
  SID=$(curl -s -X POST localhost:8805/api/projects/demo/slots -H 'content-type: application/json' -d "{\"name\":\"$n\",\"hostname\":\"${n^^}\",\"golden_id\":\"$GID\"}" | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
  curl -s -X POST localhost:8805/api/projects/demo/slots/$SID/deploy >/dev/null
done
echo "--- /vms ---"; curl -s localhost:8805/api/projects/demo/vms
echo; echo "--- bulk start both slots ---"
IDS=$(curl -s localhost:8805/api/projects/demo/vms | python3 -c 'import sys,json;print(json.dumps([{"id":v["id"],"kind":v["kind"]} for v in json.load(sys.stdin)]))')
curl -s -X POST localhost:8805/api/projects/demo/power -H 'content-type: application/json' -d "{\"action\":\"start\",\"vms\":$IDS}"
echo; sleep 4
echo "--- /vms after start (running + vnc_port) ---"; curl -s localhost:8805/api/projects/demo/vms
echo; echo "--- bulk reboot ---"; curl -s -X POST localhost:8805/api/projects/demo/power -H 'content-type: application/json' -d "{\"action\":\"reboot\",\"vms\":$IDS}"
echo; echo "--- bulk force off ---"; curl -s -X POST localhost:8805/api/projects/demo/power -H 'content-type: application/json' -d "{\"action\":\"off\",\"vms\":$IDS}"
echo
kill $SRV 2>/dev/null; pkill -f "junior:" 2>/dev/null
rm -rf /tmp/js_m3_ws /tmp/js_m3.db /tmp/js_m3.iso
```

Expected: `/vms` lists both slots; bulk start returns `ok:true` for both and the next `/vms` shows them running with `vnc_port`s; bulk reboot returns ok; bulk force off returns ok. Then open `http://localhost:8805/` in a browser, click the project, and confirm the Control Panel shows live tiles, a tile click opens the focused console + power bar, and multi-select + the bulk bar work. Stop the server and clean up.

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/static/index.html junior_sysadmin/static/app.js junior_sysadmin/static/style.css
git commit -m "feat: lab control panel UI (VM grid, focus console, bulk power)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Gated real-QEMU power test

Prove the QMP power channel against a real running VM: pause→paused, resume→running, reboot, Ctrl+Alt+Del, force-off→stopped.

**Files:**
- Create: `tests/test_power_qemu.py`

- [ ] **Step 1: Write the gated test**

```python
# tests/test_power_qemu.py
"""Real-QEMU power-channel smoke test. Skipped when qemu is absent. Boots a real
diskless VM (firmware, 'running') and exercises QMP power actions."""

import shutil
import time

import pytest

from junior_sysadmin import power, sessions
from junior_sysadmin.runtime import LaunchSpec, QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None,
    reason="qemu not installed",
)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def _status(rt, qmp):
    return rt.qmp_execute(qmp, "query-status")["return"]["status"]


def test_power_pause_resume_reboot_cad_off(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)
    spec = LaunchSpec(name="junior:pwr_01", disk=str(disk),
                      vnc_display=0, qmp_path="", accel="tcg")
    sess = sessions.start_session(tmp_path, "pwr_01", spec, rt)
    qmp = None
    try:
        from junior_sysadmin.sessions import qmp_path as _qp
        qmp = _qp(tmp_path, "pwr_01")
        assert _wait(lambda: qmp.exists()), "qmp socket never appeared"
        # diskless VM is 'running' (firmware loop)
        assert _wait(lambda: _status(rt, qmp) == "running")

        power.power_action(tmp_path, "pwr_01", rt, "pause")
        assert _wait(lambda: _status(rt, qmp) == "paused")

        power.power_action(tmp_path, "pwr_01", rt, "resume")
        assert _wait(lambda: _status(rt, qmp) == "running")

        # reboot + Ctrl+Alt+Del must be accepted by QEMU without error
        power.power_action(tmp_path, "pwr_01", rt, "reboot")
        power.power_action(tmp_path, "pwr_01", rt, "cad")
        assert _wait(lambda: _status(rt, qmp) == "running")
    finally:
        power.power_action(tmp_path, "pwr_01", rt, "off")

    assert _wait(lambda: not rt.process_alive(sess["pid"]))
    assert sessions.reconcile(tmp_path, "pwr_01", rt) == sessions.RunStatus.STOPPED
```

- [ ] **Step 2: Run the gated test (QEMU installed here)**

Run: `.venv/bin/python -m pytest tests/test_power_qemu.py -v`
Expected: PASS (1 passed). If `send-key` (cad) or `system_reset` is rejected, report the exact QMP error — the qcodes `ctrl`/`alt`/`delete` are standard, so it should be accepted. Do not weaken assertions.

- [ ] **Step 3: Run the full suite + confirm no leaked qemu**

Run: `.venv/bin/python -m pytest -q`
Then: `pgrep -af "qemu-system" | grep -i junior || echo "no live junior qemu"`
Expected: all green; no leaked qemu.

- [ ] **Step 4: Commit**

```bash
git add tests/test_power_qemu.py
git commit -m "test: gated real-QEMU power channel (pause/resume/reboot/cad/off)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Run the full suite (incl. gated real-QEMU)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass.

- [ ] **Confirm clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

| Requirement (PLAN.md *Lab Control Panel*) | Task(s) |
|-------------------------------------------|---------|
| Grid/wall of all project VMs (slots + golden builders) | Task 2 (`/vms`), Task 4 (grid) |
| Focus a tile for full keyboard/mouse + control bar | Task 4 (`focusVm` → M2b `VNCViewer` + control bar) |
| Unfocused tiles = periodic screenshots; focused = WS stream | Task 4 (screenshot polling vs focused viewer) |
| Power (QMP): shutdown / reboot / force-off / pause / resume | Task 1 (power channel), Task 3 (bulk) |
| Start (app launch), per-kind | Task 3 (bulk start dispatch) |
| Ctrl+Alt+Del via send-key | Task 1 (`cad` → QMP send-key) |
| Multi-select bulk power | Task 3 (endpoint), Task 4 (bulk bar) |
| Input stays single-focus (no broadcast typing) | Task 4 (only focused tile opens a viewer; bulk limited to power + C-A-D) |
| Power acts on the verified owned process; force-off never deletes persistent disks | Task 1 (uses sessions/terminate; never touches disks) |
| Destructive actions confirm; events emitted | Task 4 (confirm on force-off); power actions are runtime-only |
| Real-QEMU verification | Task 5 |

**Deliberately deferred (not in M3):**
- Management VMs in the grid → appear automatically once M4 adds them (the `/vms` endpoint + grid are kind-generic; only the mvm aggregation line is added in M4).
- A control-lock / one-controller-N-viewer mode and broadcast input → later option (v1 is single-focus, free-for-all per PLAN).
- Power-action events: power actions are runtime-only (no manifest change); if an audit trail for power ops is wanted, add `_emit` calls — noted, not required by M3's core.
