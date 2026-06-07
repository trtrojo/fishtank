# M4a — Management VM Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Traditional persistent "pet" management VMs (domain controller, jump box, router, mirror, tooling): a named VM with a **persistent** disk that boots on the project's isolated inner network, optionally with an external (NAT) NIC so it can route/provide IP service for the lab. Lifecycle `stopped ↔ running` (running is reconciled, never stored). Create / install / edit / start / stop / console / delete. (The snapshot tree is **M4b**.)

**Architecture:** A `ManagementVM` dataclass (persistent `active_disk`, dual-NIC config, `snapshots: []` placeholder for M4b) parsed at the service boundary, mirroring goldens/slots. `management.py` is the domain service (`_load`/`_save`/`_find`/`_emit` like the others), driven through the Runtime port. A management VM is **dual-NIC**: always on the project's QEMU `socket`/`mcast` inner segment with a deterministic MAC (allocated from a high index range so it never collides with slot MACs), plus an optional **external user-mode NAT NIC**. `build_qemu_argv` becomes additive so a VM can have inner + external NICs at once. The M1b console is generalized to a third `management` kind; `/vms` and the M3 control panel include mgmt VMs for free.

**Tech Stack:** Python 3.12 stdlib; reuses M0–M3 (`sessions`, `runtime`, `network`, `console`, `app`, `goldens`/`slots` patterns). **No new dependencies.** QEMU 8.2 for the gated test.

---

## Spec references

Implements **M4** (management-VM half) of `PLAN.md` (*Management VM*, *Project Networking*):

> Management VM — a traditional persistent "pet" VM (domain controller, jump box, router, mirror, tooling). Has a persistent disk and snapshots… `stopped ↔ running`… Runtime destroy / stop never deletes the persistent disk… Internet access requires a management VM acting as a router/gateway: it adds one external NIC (NAT/user, or tap to an existing host bridge — never auto-created) and routes for the inner segment.

### Design decisions baked into this plan

- **Running is reconciled, never stored** (PLAN Runtime Model). The `ManagementVM` model has **no** persisted `state` field; `mvm_status` computes `running` via `sessions.reconcile`. (The `state:"stopped"` in PLAN's manifest example is illustrative.)
- **Persistent disk.** `stop`/reconcile never delete `active.qcow2`. Only an explicit `delete` removes the VM's directory.
- **Dual-NIC, deterministic inner MAC.** Inner NIC = project `socket`/`mcast` segment + a per-VM MAC allocated from index `0x8000+` (disjoint from slots' `0x0001+`, so the shared segment never has a MAC clash). External NIC = `null | {"mode":"user"}` (QEMU user-mode NAT). `build_qemu_argv` is refactored to emit NICs **additively** (inner and external together) while preserving the golden-builder `nat` and slot `inner_mcast` behaviors.
- **tap deferred.** `external_nic` `{"mode":"tap","bridge":...}` is out of M4a (needs an existing host bridge + privileges; never auto-create). Noted; only user-mode NAT is wired.
- **Install via CD, like the builder.** `create_mvm` takes an optional install ISO (copied into `isos/`, stored as the VM's `cd`); it's mounted with `-boot order=dc` so the VM boots the installer on a blank disk and the disk thereafter. The CD is editable (set to none after install).
- **Snapshot model defined now, operations in M4b.** The `Snapshot` dataclass + `ManagementVM.snapshots`/`current_parent` exist in M4a (round-trip), so M4b only adds the tree operations.
- **Reuse, don't rebuild.** Console (M1b), `/vms` (M3), and the control panel get the `management` kind with minimal additions.

## File Structure (M4a)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/models.py` | (modify) add `Snapshot` + `ManagementVM` |
| `junior_sysadmin/runtime.py` | (modify) `LaunchSpec.external_nic`; `build_qemu_argv` additive NICs |
| `junior_sysadmin/management.py` | mgmt-VM service (create/edit/delete/start/stop/status/reconcile_all) + `MgmtError` family |
| `junior_sysadmin/console.py` | (modify) register the `management` console kind |
| `junior_sysadmin/app.py` | (modify) mgmt-VM routes + `/vms` inclusion |
| `junior_sysadmin/static/*` | (modify) management-VM panel |
| `tests/test_*.py` | unit tests (FakeRuntime) + a gated real-QEMU mgmt-VM test |

---

## Task 1: Management VM + Snapshot models

`ManagementVM` (persistent disk, dual-NIC, no stored state) and `Snapshot` (used by M4b), parsed at the service boundary.

**Files:**
- Modify: `junior_sysadmin/models.py`
- Test: `tests/test_models_mvm.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models_mvm.py
from junior_sysadmin.models import Hardware, ManagementVM, QemuOpts, Snapshot


def _mvm() -> ManagementVM:
    return ManagementVM(
        id="mvm_01", name="dc01",
        active_disk="management/dc01/active.qcow2", current_parent="snp_01",
        hardware=Hardware(ram_mb=2048, cpu=2, display="1024x768"),
        qemu=QemuOpts(nic_model="rtl8139", disk_bus="ide", extra_args=[]),
        inner_nic_mac="52:54:0c:22:80:01",
        external_nic={"mode": "user"}, cd="isos/win2003.iso",
        snapshots=[Snapshot(id="snp_01", label="clean", description="",
                            disk="management/dc01/snp_01.qcow2", parent=None,
                            protected=False, created_at="2026-06-07T00:00:00Z")],
    )


def test_roundtrip_full():
    m = _mvm()
    assert ManagementVM.from_dict(m.to_dict()) == m


def test_roundtrip_minimal_no_snapshots_no_external():
    m = ManagementVM(
        id="mvm_02", name="jump", active_disk="management/jump/active.qcow2",
        current_parent=None, hardware=Hardware(), qemu=QemuOpts(),
        inner_nic_mac="52:54:0c:22:80:02", external_nic=None, cd=None,
        snapshots=[],
    )
    d = m.to_dict()
    assert d["external_nic"] is None and d["cd"] is None and d["snapshots"] == []
    assert d["current_parent"] is None
    assert ManagementVM.from_dict(d) == m


def test_snapshot_roundtrip():
    s = Snapshot(id="snp_01", label="clean", description="post-install",
                 disk="management/dc01/snp_01.qcow2", parent="snp_00",
                 protected=True, created_at="2026-06-07T00:00:00Z")
    assert Snapshot.from_dict(s.to_dict()) == s
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_models_mvm.py -v`
Expected: FAIL — `ImportError: cannot import name 'ManagementVM'`

- [ ] **Step 3: Append to `junior_sysadmin/models.py`**

```python
@dataclass
class Snapshot:
    id: str
    label: str
    description: str
    disk: str                         # lab-relative qcow2 path
    parent: str | None                # parent snapshot id, or None (base)
    protected: bool = False
    created_at: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "label": self.label,
                "description": self.description, "disk": self.disk,
                "parent": self.parent, "protected": self.protected,
                "created_at": self.created_at}

    @classmethod
    def from_dict(cls, d: dict) -> "Snapshot":
        return cls(id=d["id"], label=d["label"], description=d.get("description", ""),
                   disk=d["disk"], parent=d.get("parent"),
                   protected=d.get("protected", False),
                   created_at=d.get("created_at", ""))


@dataclass
class ManagementVM:
    id: str
    name: str
    active_disk: str                  # lab-relative qcow2 (persistent, overlay leaf)
    current_parent: str | None        # snapshot id the active overlays, or None
    hardware: Hardware
    qemu: QemuOpts
    inner_nic_mac: str
    external_nic: dict | None = None  # None | {"mode": "user"} (NAT)
    cd: str | None = None             # lab-relative install/tools ISO, or None
    snapshots: list = field(default_factory=list)   # list[Snapshot]

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name, "active_disk": self.active_disk,
            "current_parent": self.current_parent,
            "hardware": self.hardware.to_dict(), "qemu": self.qemu.to_dict(),
            "inner_nic_mac": self.inner_nic_mac, "external_nic": self.external_nic,
            "cd": self.cd, "snapshots": [s.to_dict() for s in self.snapshots],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ManagementVM":
        return cls(
            id=d["id"], name=d["name"], active_disk=d["active_disk"],
            current_parent=d.get("current_parent"),
            hardware=Hardware.from_dict(d["hardware"]),
            qemu=QemuOpts.from_dict(d["qemu"]),
            inner_nic_mac=d["inner_nic_mac"], external_nic=d.get("external_nic"),
            cd=d.get("cd"),
            snapshots=[Snapshot.from_dict(s) for s in d.get("snapshots", [])],
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_models_mvm.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/models.py tests/test_models_mvm.py
git commit -m "feat: ManagementVM + Snapshot models

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: build_qemu_argv additive NICs + external NIC

Make a VM able to have an inner NIC **and** an external NIC at once, preserving the existing golden-builder/slot behaviors.

**Files:**
- Modify: `junior_sysadmin/runtime.py`
- Test: `tests/test_runtime_argv_mvm.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_runtime_argv_mvm.py
from junior_sysadmin.runtime import LaunchSpec, build_qemu_argv


def _spec(**kw):
    base = dict(name="junior:mvm_01", disk="/lab/management/dc01/active.qcow2",
                vnc_display=4, qmp_path="/lab/run/mvm_01.qmp")
    base.update(kw)
    return LaunchSpec(**base)


def _pairs(argv):
    return list(zip(argv, argv[1:]))


def test_inner_plus_external_user_nic():
    argv = build_qemu_argv(_spec(inner_mcast="239.1.2.3", inner_port=9999,
                                 mac="52:54:0c:22:80:01", nic_model="rtl8139",
                                 external_nic="user"))
    assert ("-netdev", "socket,id=n0,mcast=239.1.2.3:9999") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=n0,mac=52:54:0c:22:80:01") in _pairs(argv)
    assert ("-netdev", "user,id=ext0") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=ext0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_external_only():
    argv = build_qemu_argv(_spec(external_nic="user"))
    assert ("-netdev", "user,id=ext0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_no_nics_still_nic_none():
    argv = build_qemu_argv(_spec())
    assert ("-nic", "none") in _pairs(argv)


def test_golden_builder_nat_still_works():
    argv = build_qemu_argv(_spec(nat=True))
    assert ("-netdev", "user,id=net0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_slot_inner_only_still_works():
    argv = build_qemu_argv(_spec(inner_mcast="239.9.9.9", inner_port=5,
                                 mac="52:54:0c:22:00:01"))
    assert ("-netdev", "socket,id=n0,mcast=239.9.9.9:5") in _pairs(argv)
    assert "user,id=ext0" not in argv
    assert ("-nic", "none") not in _pairs(argv)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_runtime_argv_mvm.py -v`
Expected: FAIL — `TypeError: ... unexpected keyword argument 'external_nic'`

- [ ] **Step 3: Modify `junior_sysadmin/runtime.py`**

Add to `LaunchSpec` (after `cds`):

```python
    external_nic: str | None = None    # None | "user" (NAT) — mgmt VM external NIC
```

In `build_qemu_argv`, replace the whole NIC block (the `if spec.inner_mcast: … elif spec.nat: … else: -nic none`) with an additive version:

```python
    nics: list[tuple[str, str]] = []   # (netdev, device)
    if spec.inner_mcast:
        if spec.inner_port is None:
            raise ValueError("inner_port is required when inner_mcast is set")
        dev = f"{spec.nic_model},netdev=n0"
        if spec.mac:
            dev += f",mac={spec.mac}"
        nics.append((f"socket,id=n0,mcast={spec.inner_mcast}:{spec.inner_port}", dev))
    if spec.nat:
        nics.append(("user,id=net0", f"{spec.nic_model},netdev=net0"))
    if spec.external_nic == "user":
        nics.append(("user,id=ext0", f"{spec.nic_model},netdev=ext0"))
    if nics:
        for netdev, device in nics:
            argv += ["-netdev", netdev, "-device", device]
    else:
        argv += ["-nic", "none"]
```

(Leave the disk, cd_iso, floppy, cds, vga/vnc/qmp, and extra_args sections unchanged.)

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_runtime_argv_mvm.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Run the full suite (M1a/M2b argv tests must still pass)**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/runtime.py tests/test_runtime_argv_mvm.py
git commit -m "feat: additive QEMU NICs + external user NIC (dual-NIC management VMs)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Management service — create / edit / delete

**Files:**
- Create: `junior_sysadmin/management.py`
- Test: `tests/test_management_crud.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_management_crud.py
import pytest

from junior_sysadmin import management, projects
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "win2003.iso"
    iso.write_text("iso")
    return workspace, idx, FakeRuntime(), iso


def test_create_mvm_persistent_disk_and_identity(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt,
                              install_iso=iso, disk_size_gb=20,
                              external_nic={"mode": "user"})
    root = workspace / "projects" / "corp-lab"
    assert m.name == "dc01"
    assert m.active_disk == "management/dc01/active.qcow2"
    assert (root / m.active_disk).exists()             # persistent disk created
    assert m.inner_nic_mac.startswith("52:54:")
    assert m.external_nic == {"mode": "user"}
    assert m.cd and m.cd.startswith("isos/")
    assert (root / m.cd).exists()                      # install ISO copied in
    assert m.current_parent is None and m.snapshots == []
    assert any(e["operation"] == "mvm.create" for e in idx.list_events())


def test_mvm_mac_in_high_range_disjoint_from_slots(env):
    workspace, idx, rt, iso = env
    a = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    b = management.create_mvm(workspace, "corp-lab", "dc02", idx, rt, install_iso=iso)
    # high range (0x8000+) so it can't collide with slot MACs (0x0001+)
    for m in (a, b):
        octets = m.inner_nic_mac.split(":")
        idx_val = (int(octets[4], 16) << 8) | int(octets[5], 16)
        assert idx_val >= 0x8000
    assert a.inner_nic_mac != b.inner_nic_mac


def test_create_duplicate_name_rejected(env):
    workspace, idx, rt, iso = env
    management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    with pytest.raises(management.MgmtExistsError):
        management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)


def test_edit_external_nic_and_cd(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    out = management.edit_mvm(workspace, "corp-lab", m.id, idx,
                              external_nic=None, cd=None,
                              hardware={"ram_mb": 4096})
    assert out.external_nic is None and out.cd is None
    assert out.hardware.ram_mb == 4096


def test_delete_mvm_removes_dir(env):
    workspace, idx, rt, iso = env
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt, install_iso=iso)
    root = workspace / "projects" / "corp-lab"
    management.delete_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert not (root / "management" / "dc01").exists()
    _, lab, ms = management._load(workspace, "corp-lab")
    assert ms == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_management_crud.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.management'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/management.py
"""Management VM domain service: persistent 'pet' VMs (DC, jump box, router,
mirror, tooling) on the project's isolated inner network, optionally with an
external NAT NIC. Lifecycle stopped<->running (running is reconciled). The
snapshot tree is implemented in M4b on top of this model.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import network, paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import Hardware, ManagementVM, QemuOpts
from .runtime import LaunchSpec, Runtime
from .slug import slugify

_MVM_MAC_BASE = 0x8000          # disjoint from slot MAC index range (0x0001+)


class MgmtError(Exception):
    pass


class MgmtNotFoundError(MgmtError):
    pass


class MgmtStateError(MgmtError):
    pass


class MgmtExistsError(MgmtError):
    pass


def _load(workspace_root: Path, slug: str) -> tuple[Path, Lab, list[ManagementVM]]:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    lab = read_lab(root)
    return root, lab, [ManagementVM.from_dict(d) for d in lab.management_vms]


def _save(root: Path, lab: Lab, mvms: list[ManagementVM]) -> None:
    lab.management_vms = [m.to_dict() for m in mvms]
    write_lab(root, lab)


def _find(mvms: list[ManagementVM], mvm_id: str) -> ManagementVM:
    for m in mvms:
        if m.id == mvm_id:
            return m
    raise MgmtNotFoundError(mvm_id)


def _emit(root: Path, slug: str, index: Index, mvm_id: str, operation: str,
          message: str, *, severity: str = "info", status: str = "ok",
          affected: list | None = None, now: str | None = None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity=severity, actor="operator",
        target_type="mvm", target_id=mvm_id, operation=operation, status=status,
        message=message, affected_artifacts=affected or [], preserved_artifacts=[],
        remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)


def _next_mac(slug: str, mvms: list[ManagementVM]) -> str:
    used = set()
    for m in mvms:
        parts = m.inner_nic_mac.split(":")
        used.add((int(parts[4], 16) << 8) | int(parts[5], 16))
    idx = _MVM_MAC_BASE
    while idx in used:
        idx += 1
    return network.slot_mac(slug, idx)


def create_mvm(workspace_root: Path, slug: str, name: str, index: Index,
               runtime: Runtime, *, install_iso: Path | None = None,
               disk_size_gb: int = 20, ram_mb: int = 1024, cpu: int = 1,
               external_nic: dict | None = None,
               now_iso: str | None = None) -> ManagementVM:
    root, lab, mvms = _load(workspace_root, slug)
    mname = slugify(name)
    if any(m.name == mname for m in mvms):
        raise MgmtExistsError(mname)

    active_rel = f"management/{mname}/active.qcow2"
    runtime.create_disk(root / active_rel, disk_size_gb)

    cd = None
    if install_iso is not None:
        install_iso = Path(install_iso)
        if not install_iso.exists():
            raise MgmtError(f"install ISO not found: {install_iso}")
        cd = f"isos/{install_iso.name}"
        (root / cd).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(install_iso, root / cd)

    mvm = ManagementVM(
        id=new_id("mvm"), name=mname, active_disk=active_rel, current_parent=None,
        hardware=Hardware(ram_mb=ram_mb, cpu=cpu), qemu=QemuOpts(),
        inner_nic_mac=_next_mac(lab.project.slug, mvms),
        external_nic=external_nic, cd=cd, snapshots=[],
    )
    mvms.append(mvm)
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm.id, "mvm.create",
          f"Created management VM {mname}", affected=[active_rel], now=now_iso)
    return mvm


def edit_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index, *,
             external_nic: dict | None = "__unset__", cd: str | None = "__unset__",
             hardware: dict | None = None, now_iso: str | None = None) -> ManagementVM:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if external_nic != "__unset__":
        m.external_nic = external_nic
    if cd != "__unset__":
        m.cd = cd
    if hardware is not None:
        m.hardware = Hardware.from_dict({**m.hardware.to_dict(), **hardware})
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.edit", f"Edited management VM {m.name}",
          now=now_iso)
    return m


def delete_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
               runtime: Runtime, now_iso: str | None = None) -> None:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    if sessions.is_running(root, mvm_id, runtime):
        raise MgmtStateError("stop the management VM before deleting")
    shutil.rmtree(root / "management" / m.name, ignore_errors=True)
    mvms = [x for x in mvms if x.id != mvm_id]
    _save(root, lab, mvms)
    _emit(root, slug, index, mvm_id, "mvm.delete",
          f"Deleted management VM {m.name}", severity="warning",
          affected=[f"management/{m.name}"], now=now_iso)
```

Note the `edit_mvm` sentinel `"__unset__"` distinguishes "not provided" from "set to None" (so an operator *can* clear `external_nic`/`cd`).

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_management_crud.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/management.py tests/test_management_crud.py
git commit -m "feat: management VM service - create/edit/delete + MAC allocation

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: Management service — start / stop / status / reconcile

**Files:**
- Modify: `junior_sysadmin/management.py`
- Test: `tests/test_management_runtime.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_management_runtime.py
import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    rt = FakeRuntime()
    m = management.create_mvm(workspace, "corp-lab", "dc01", idx, rt,
                              install_iso=iso, ram_mb=2048, cpu=2,
                              external_nic={"mode": "user"})
    return workspace, idx, rt, m


def test_start_boots_dual_nic_with_persistent_disk(env):
    workspace, idx, rt, m = env
    session = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    spec = rt.launched[session["pid"]]
    assert spec.name == f"junior:{m.id}"
    assert spec.disk.endswith("management/dc01/active.qcow2")
    assert spec.mac == m.inner_nic_mac
    assert spec.inner_mcast and spec.inner_port      # inner segment
    assert spec.external_nic == "user"               # external NAT NIC
    assert spec.cd_iso.endswith("win2003.iso")       # install CD mounted
    assert spec.ram_mb == 2048 and spec.cpu == 2
    assert management.mvm_status(workspace, "corp-lab", m.id, rt)["running"] is True


def test_start_idempotent(env):
    workspace, idx, rt, m = env
    a = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    b = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert a["pid"] == b["pid"]
    assert len(rt.launched) == 1


def test_stop_preserves_persistent_disk(env):
    workspace, idx, rt, m = env
    root = workspace / "projects" / "corp-lab"
    management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    management.stop_mvm(workspace, "corp-lab", m.id, idx, rt, force=True)
    assert management.mvm_status(workspace, "corp-lab", m.id, rt)["running"] is False
    assert (root / m.active_disk).exists()           # persistent disk NOT deleted


def test_no_external_nic_when_none(env):
    workspace, idx, rt, m = env
    management.edit_mvm(workspace, "corp-lab", m.id, idx, external_nic=None)
    session = management.start_mvm(workspace, "corp-lab", m.id, idx, rt)
    assert rt.launched[session["pid"]].external_nic is None


def test_reconcile_all_tolerates_empty(tmp_path):
    rt = FakeRuntime()
    management.reconcile_all(tmp_path / "workspace", rt)   # no projects dir
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_management_runtime.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.management' has no attribute 'start_mvm'`

- [ ] **Step 3: Append to `junior_sysadmin/management.py`**

```python
def _launch_spec(root: Path, slug: str, m: ManagementVM) -> LaunchSpec:
    ext = "user" if (m.external_nic and m.external_nic.get("mode") == "user") else None
    cd = str((root / m.cd).resolve()) if m.cd else None
    return LaunchSpec(
        name=f"junior:{m.id}",
        disk=str((root / m.active_disk).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=m.qemu.disk_bus, nic_model=m.qemu.nic_model,
        ram_mb=m.hardware.ram_mb, cpu=m.hardware.cpu,
        cd_iso=cd, mac=m.inner_nic_mac,
        inner_mcast=network.mcast_address(slug), inner_port=network.mcast_port(slug),
        external_nic=ext, extra_args=list(m.qemu.extra_args),
    )


def start_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
              runtime: Runtime, now_iso: str | None = None) -> dict:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    existing = sessions.read_session(root, mvm_id)
    if existing and sessions.is_running(root, mvm_id, runtime):
        return existing
    spec = _launch_spec(root, lab.project.slug, m)
    session = sessions.start_session(root, mvm_id, spec, runtime)
    _emit(root, slug, index, mvm_id, "mvm.start",
          f"Started management VM {m.name} (VNC 127.0.0.1:{session['vnc_port']})",
          now=now_iso)
    return session


def stop_mvm(workspace_root: Path, slug: str, mvm_id: str, index: Index,
             runtime: Runtime, force: bool = False,
             now_iso: str | None = None) -> None:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    sessions.stop_session(root, mvm_id, runtime, force=force)   # never deletes the disk
    _emit(root, slug, index, mvm_id, "mvm.stop",
          f"Stopped management VM {m.name} (force={force})",
          severity="warning" if force else "info", now=now_iso)


def mvm_status(workspace_root: Path, slug: str, mvm_id: str,
               runtime: Runtime) -> dict:
    root, lab, mvms = _load(workspace_root, slug)
    m = _find(mvms, mvm_id)
    running = sessions.is_running(root, mvm_id, runtime)
    session = sessions.read_session(root, mvm_id) if running else None
    return {**m.to_dict(), "running": running, "session": session}


def reconcile_all(workspace_root: Path, runtime: Runtime) -> None:
    """Reconcile every management VM's runtime session across all labs."""
    projects_dir = Path(workspace_root) / "projects"
    if not projects_dir.exists():
        return
    for lab_json in sorted(projects_dir.glob("*/lab.json")):
        root = lab_json.parent
        lab = read_lab(root)
        for d in lab.management_vms:
            sessions.reconcile(root, d["id"], runtime)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_management_runtime.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/management.py tests/test_management_runtime.py
git commit -m "feat: management VM service - start/stop/status/reconcile (persistent disk)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: FastAPI routes + /vms + control-panel + console kind

Expose management VMs over HTTP, include them in `/vms` (so the M3 control panel shows them), and give them an in-browser console.

**Files:**
- Modify: `junior_sysadmin/app.py`, `junior_sysadmin/console.py`
- Test: `tests/test_app_management.py`, `tests/test_console_management.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_app_management.py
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
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    return client, rt, str(iso)


def _create(client, iso, name="dc01"):
    return client.post("/api/projects/corp-lab/management",
                       json={"name": name, "install_iso": iso, "disk_size_gb": 20,
                             "external_nic": {"mode": "user"}})


def test_create_list_management_vm(ctx):
    client, rt, iso = ctx
    r = _create(client, iso)
    assert r.status_code == 201
    mid = r.json()["id"]
    r = client.get("/api/projects/corp-lab/management")
    assert [m["id"] for m in r.json()] == [mid]
    assert r.json()[0]["running"] is False


def test_full_lifecycle(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    assert client.post(f"/api/projects/corp-lab/management/{mid}/start").json()["vnc_port"] >= 5901
    assert client.get(f"/api/projects/corp-lab/management/{mid}").json()["running"] is True
    assert client.post(f"/api/projects/corp-lab/management/{mid}/stop", json={"force": True}).status_code == 200
    assert client.delete(f"/api/projects/corp-lab/management/{mid}").status_code == 204
    assert client.get("/api/projects/corp-lab/management").json() == []


def test_edit_management_vm(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    r = client.patch(f"/api/projects/corp-lab/management/{mid}",
                     json={"external_nic": None, "hardware": {"ram_mb": 4096}})
    assert r.json()["external_nic"] is None
    assert r.json()["hardware"]["ram_mb"] == 4096


def test_management_vm_appears_in_vms(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    client.post(f"/api/projects/corp-lab/management/{mid}/start")
    vms = client.get("/api/projects/corp-lab/vms").json()
    mgmt = [v for v in vms if v["kind"] == "management"]
    assert len(mgmt) == 1 and mgmt[0]["id"] == mid and mgmt[0]["running"] is True


def test_management_missing_project_404(ctx):
    client, rt, iso = ctx
    assert client.get("/api/projects/nope/management/mvm_x").status_code == 404
    assert client.post("/api/projects/nope/management/mvm_x/start").status_code == 404
```

```python
# tests/test_console_management.py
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
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    mid = client.post("/api/projects/corp-lab/management",
                      json={"name": "dc01", "install_iso": str(iso)}).json()["id"]
    client.post(f"/api/projects/corp-lab/management/{mid}/start")
    return client, console, mid


def test_management_console_meta(ctx):
    client, console, mid = ctx
    r = client.get(f"/api/projects/corp-lab/management/{mid}/console")
    assert r.status_code == 200
    assert r.json()["id"] == mid and r.json()["name"] == "dc01"


def test_management_console_screenshot(ctx):
    client, console, mid = ctx
    r = client.get(f"/api/projects/corp-lab/management/{mid}/console/screenshot")
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_app_management.py tests/test_console_management.py -v`
Expected: FAIL — routes don't exist (404).

- [ ] **Step 3: Add the `management` console kind in `junior_sysadmin/console.py`**

Add a name helper next to `_golden_name`/`_slot_name`:

```python
def _mvm_name(config: Config, runtime: Runtime, slug: str, vm_id: str) -> str:
    from . import management
    return management.mvm_status(config.workspace_root, slug, vm_id, runtime)["name"]
```

And register it next to the others (after `_register("slots", _slot_name)`):

```python
    _register("management", _mvm_name)
```

- [ ] **Step 4: Add management routes + /vms inclusion in `junior_sysadmin/app.py`**

Add `management` to the services import: `from . import goldens, management, power, projects, slots`. Add Pydantic models:

```python
class CreateMvm(BaseModel):
    name: str
    install_iso: str | None = None
    disk_size_gb: int = 20
    ram_mb: int = 1024
    cpu: int = 1
    external_nic: dict | None = None


class EditMvm(BaseModel):
    external_nic: dict | None = None
    cd: str | None = None
    hardware: dict | None = None
    _set: list = []   # unused; see note


class StopMvm(BaseModel):
    force: bool = False
```

(Note: for `edit`, to support clearing `external_nic`/`cd` to null, the route passes only the fields present in the request body — use `body.model_dump(exclude_unset=True)` to detect which were sent; see the route.)

In `create_app`, after `slots.reconcile_all(...)`, add `management.reconcile_all(config.workspace_root, runtime)`.

In `list_vms`, after the slots loop, add the management VMs:

```python
        for d in lab.management_vms:
            st = management.mvm_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "management", "id": d["id"], "name": st["name"],
                        "state": "running" if st["running"] else "stopped",
                        "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port")})
```

Add the routes before `@app.get("/")`:

```python
    @app.get("/api/projects/{slug}/management")
    def list_mvms(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        lab = read_lab(config.workspace_root / "projects" / slug)
        return [management.mvm_status(config.workspace_root, slug, d["id"], runtime)
                for d in lab.management_vms]

    @app.post("/api/projects/{slug}/management", status_code=201)
    def create_mvm(slug: str, body: CreateMvm) -> dict:
        try:
            m = management.create_mvm(
                config.workspace_root, slug, body.name, index, runtime,
                install_iso=Path(body.install_iso) if body.install_iso else None,
                disk_size_gb=body.disk_size_gb, ram_mb=body.ram_mb, cpu=body.cpu,
                external_nic=body.external_nic)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtExistsError:
            raise HTTPException(status_code=409, detail="management VM name exists")
        except management.MgmtError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return m.to_dict()

    @app.get("/api/projects/{slug}/management/{mid}")
    def get_mvm(slug: str, mid: str) -> dict:
        try:
            return management.mvm_status(config.workspace_root, slug, mid, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")

    @app.patch("/api/projects/{slug}/management/{mid}")
    def edit_mvm(slug: str, mid: str, body: EditMvm) -> dict:
        fields = body.model_dump(exclude_unset=True)
        kw = {}
        if "external_nic" in fields:
            kw["external_nic"] = fields["external_nic"]
        if "cd" in fields:
            kw["cd"] = fields["cd"]
        if "hardware" in fields:
            kw["hardware"] = fields["hardware"]
        try:
            m = management.edit_mvm(config.workspace_root, slug, mid, index, **kw)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")
        return m.to_dict()

    @app.delete("/api/projects/{slug}/management/{mid}", status_code=204)
    def delete_mvm(slug: str, mid: str) -> None:
        try:
            management.delete_mvm(config.workspace_root, slug, mid, index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")
        except management.MgmtStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        console.close(mid)

    @app.post("/api/projects/{slug}/management/{mid}/start")
    def start_mvm(slug: str, mid: str) -> dict:
        try:
            return management.start_mvm(config.workspace_root, slug, mid, index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")

    @app.post("/api/projects/{slug}/management/{mid}/stop")
    def stop_mvm(slug: str, mid: str, body: StopMvm) -> dict:
        try:
            management.stop_mvm(config.workspace_root, slug, mid, index, runtime,
                                force=body.force)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")
        console.close(mid)
        return {"stopped": True}
```

Also add `management` as a `start`-dispatchable kind in the M3 bulk-power endpoint: in `bulk_power`, the `start` branch currently handles `"golden"`/`"slot"` — add `elif kind == "management": management.start_mvm(config.workspace_root, slug, vid, index, runtime)`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_app_management.py tests/test_console_management.py -v`
Expected: PASS (5 + 2). Existing golden/slot console tests must still pass.

- [ ] **Step 6: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add junior_sysadmin/app.py junior_sysadmin/console.py tests/test_app_management.py tests/test_console_management.py
git commit -m "feat: management VM routes + /vms + console kind + bulk-start dispatch

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: Management VM UI + gated real-QEMU test

A management-VM panel (create/start/stop/edit/delete + console), and a gated real-QEMU test (dual-NIC boot, persistent disk survives stop).

**Files:**
- Modify: `junior_sysadmin/static/index.html`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/style.css`
- Create: `tests/test_management_qemu.py`

- [ ] **Step 1: Add the management panel to `static/index.html`**

After the slots panel, before the control-panel section:

```html
      <section class="panel">
        <h2 id="mvm-title">Management VMs</h2>
        <p id="mvm-hint" class="muted">Select a project to manage VMs.</p>
        <form id="mvm-form" class="inline-form hidden">
          <input id="mvm-name" placeholder="Name (dc01)" autocomplete="off" required />
          <input id="mvm-iso" placeholder="Install ISO path (host, optional)" autocomplete="off" />
          <input id="mvm-size" type="number" min="1" value="20" title="Disk GB" />
          <label><input id="mvm-nat" type="checkbox" /> Internet (NAT)</label>
          <button type="submit">Create VM</button>
        </form>
        <ul id="mvms" class="list"></ul>
      </section>
```

- [ ] **Step 2: Add the management UI logic to `static/app.js`**

Append an `mvmApi` (list/create/start/stop/remove) and `refreshMvms()` mirroring `refreshSlots`: list management VMs; render each with state (running/stopped) + VNC port; per-state buttons — stopped → Start / Delete; running → Stop / Console (`openConsole(selectedSlug, "management", m.id, m.name)`). The create form posts `{name, install_iso (or null if blank), disk_size_gb, external_nic: nat ? {mode:"user"} : null}`. Wire `refreshMvms()` into `selectProject` (after `refreshSlots()`) and reveal `#mvm-form` / hide `#mvm-hint`; add `refreshMvms()` to the Refresh button handler. Use `textContent` for server strings.

- [ ] **Step 3: CSS**

No new rules needed (reuse `.list`, `.muted`, `.hidden`).

- [ ] **Step 4: Write the gated real-QEMU test (`tests/test_management_qemu.py`)**

```python
"""Real-QEMU management-VM smoke test. Skipped when qemu is absent. Boots a
dual-NIC (inner socket/mcast + external user NAT) persistent VM and verifies QMP
+ that stop preserves the persistent disk."""

import shutil
import time

import pytest

from junior_sysadmin import management, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.runtime import QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def _wait(pred, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.2)
    return False


def test_mvm_boots_dual_nic_and_disk_persists(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    rt = QemuRuntime()
    projects.create_project(workspace, "Demo", idx)
    iso = tmp_path / "x.iso"; iso.write_text("x")
    # accel=tcg via extra_args on the mvm so a diskless boot runs under tcg
    m = management.create_mvm(workspace, "demo", "dc01", idx, rt, install_iso=iso,
                              disk_size_gb=1, external_nic={"mode": "user"})
    # inject tcg accel for the headless test environment
    root, lab, ms = management._load(workspace, "demo")
    ms[0].qemu.extra_args = ["-accel", "tcg"]
    management._save(root, lab, ms)

    session = management.start_mvm(workspace, "demo", m.id, idx, rt)
    root = workspace / "projects" / "demo"
    try:
        qmp = sessions.qmp_path(root, m.id)
        assert _wait(lambda: qmp.exists())
        assert sessions.reconcile(root, m.id, rt) == sessions.RunStatus.RUNNING
        assert "return" in rt.qmp_execute(qmp, "query-status")
    finally:
        management.stop_mvm(workspace, "demo", m.id, idx, rt, force=True)
    assert _wait(lambda: sessions.reconcile(root, m.id, rt) == sessions.RunStatus.STOPPED)
    assert (root / m.active_disk).exists()      # persistent disk survives stop
```

- [ ] **Step 5: Run the gated test + manual verification**

Run: `.venv/bin/python -m pytest tests/test_management_qemu.py -v`
Expected: PASS (1 passed). The dual-NIC (inner socket/mcast + external user NAT) VM boots; if QEMU rejects the combined NIC argv, capture the run log and report.

Manual smoke (drive the API the UI uses):
```bash
cd /home/trojo/fishtank/junior_sysadmin
printf 'dummy' > /tmp/js_m4.iso
JR_WORKSPACE=/tmp/js_m4_ws JR_DB=/tmp/js_m4.db JR_PORT=8807 .venv/bin/python -m junior_sysadmin &
SRV=$!; sleep 2
curl -s -X POST localhost:8807/api/projects -H 'content-type: application/json' -d '{"name":"Demo"}' >/dev/null
MID=$(curl -s -X POST localhost:8807/api/projects/demo/management -H 'content-type: application/json' -d '{"name":"dc01","install_iso":"/tmp/js_m4.iso","disk_size_gb":1,"external_nic":{"mode":"user"}}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
echo "--- management list ---"; curl -s localhost:8807/api/projects/demo/management
echo; echo "--- /vms includes management ---"; curl -s localhost:8807/api/projects/demo/vms
echo; echo "--- start ---"; curl -s -X POST localhost:8807/api/projects/demo/management/$MID/start; sleep 4
echo; echo "--- console screenshot ---"; curl -s localhost:8807/api/projects/demo/management/$MID/console/screenshot -o /tmp/js_m4_shot.jpg -w "HTTP %{http_code} %{size_download}b\n"; file /tmp/js_m4_shot.jpg
curl -s -X POST localhost:8807/api/projects/demo/management/$MID/stop -H 'content-type: application/json' -d '{"force":true}' >/dev/null
echo "--- disk persists after stop ---"; ls -la /tmp/js_m4_ws/projects/demo/management/dc01/
kill $SRV 2>/dev/null; pkill -f "junior:" 2>/dev/null
rm -rf /tmp/js_m4_ws /tmp/js_m4.db /tmp/js_m4.iso /tmp/js_m4_shot.jpg
```
Expected: management list shows dc01; /vms includes a `"kind":"management"` entry; start returns a vnc_port; console screenshot is a real JPEG; `active.qcow2` still present after stop. Then open `http://localhost:8807/`, click the project, create/start a management VM, and open its console. Clean up.

- [ ] **Step 6: Run the full suite + confirm no leaked qemu**

Run: `.venv/bin/python -m pytest -q`
Then: `pgrep -af "qemu-system" | grep -i junior || echo "no live junior qemu"`
Expected: all green; no leaked qemu.

- [ ] **Step 7: Commit**

```bash
git add junior_sysadmin/static tests/test_management_qemu.py
git commit -m "feat: management VM UI + gated real-QEMU dual-NIC test

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Full suite (incl. gated real-QEMU)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass.

- [ ] **Clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

| Requirement (PLAN.md *Management VM* / *Project Networking*) | Task(s) |
|---|---|
| ManagementVM model: persistent disk, dual-NIC, snapshots placeholder | Task 1 |
| `stopped ↔ running` (running reconciled, not stored) | Task 4 (`mvm_status`), Task 5 (`/vms` derives state) |
| Persistent disk; stop/reconcile never deletes it | Task 4 (`stop_mvm`, gated test asserts disk survives) |
| Inner socket/mcast NIC + deterministic MAC (disjoint from slots) | Task 2 (argv), Task 3 (`_next_mac` 0x8000+) |
| Optional external NAT NIC (router/internet) | Task 2 (`external_nic="user"`), Task 3/4 |
| Install via CD (boot order=dc), editable | Task 3 (`create_mvm` cd), Task 4 (`_launch_spec` cd_iso) |
| Create / edit / delete / start / stop / status | Tasks 3, 4 |
| API + UI + control-panel inclusion | Task 5 (routes + `/vms` + bulk-start), Task 6 (UI) |
| In-browser console (3rd kind) | Task 5 (console `management` kind) |
| Real-QEMU verification (dual-NIC, disk persistence) | Task 6 |

**Deliberately deferred:**
- **Snapshot tree (create/restore/delete)** → **M4b** (the `Snapshot` model + `current_parent`/`snapshots` exist here; operations come next).
- `external_nic = {"mode":"tap","bridge":...}` (existing host bridge) → noted; only user-mode NAT wired in M4a.
- Live CD hot-swap (shared deferral with slots).
- A first-class DHCP/router preset (PLAN Gap 3 / in-lab services) — M4a gives the *mechanism* (a router mgmt VM with NAT); a turnkey preset is later.
