# M1a — Golden Build Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first real QEMU-backed slice — a golden image's `draft → finalizing → ready` lifecycle: create a blank builder disk, boot a builder VM (QEMU with VNC on loopback + QMP), reconcile "running" against the host, seal the image (`qemu-img convert`), clone-to-rebuild, and delete — exposed via API and a minimal UI.

**Architecture:** A mockable **Runtime port** (`runtime.py`) wraps every external process concern — `qemu-img`, `qemu-system`, QMP, and PID/cmdline inspection — behind a `Runtime` Protocol, so all domain logic is unit-tested against an in-memory `FakeRuntime` and only a handful of *gated* smoke tests touch real QEMU. A `sessions.py` layer owns host-specific run files (`run/<vm_id>.json|.qmp`), VNC-display allocation, and the single reconciliation mechanism ("running" = owned PID alive + cmdline marker matches). `goldens.py` is the domain service implementing the lifecycle on top of the M0 manifest (source of truth) + events + index. The FastAPI app injects a `QemuRuntime` in production and a `FakeRuntime` in tests.

**Tech Stack:** Python 3.12 stdlib only for the new code (`subprocess`, `socket`, `os`, `shutil`, `json`) — no new dependencies. QEMU 8.2 (`qemu-system-x86_64`, `qemu-img`) on the host. Builds on M0 (`manifest`, `events`, `index`, `projects`, `paths`, `ids`, `clock`, `slug`, `config`, `app`).

---

## Spec references

Implements **M1** (golden-build portion) of `PLAN.md`:

> M1 — Golden build: blank disk → boot builder VM → live console via the vendored multiplexer → finalize/seal. First real QEMU, console, and runtime reconciliation.

This plan (M1a) covers everything except the vendored in-browser console — for M1a the builder's console is QEMU's raw VNC on loopback (`127.0.0.1:5900+display`), reachable with any VNC viewer. The vendored multiplexer is **M1b** (separate plan).

Supporting spec sections: *Golden image* lifecycle, *Runtime Model* (reconciliation), *Golden Build Flow*, *Recovery and Events (lean)*, *Manifest Schema* (golden shape + `builder`), *Stack and Implementation Notes* (Runtime port).

### Design decisions baked into this plan

- **Reconciliation is PID + cmdline-marker** (not QMP-liveness). A VM is "running" iff its recorded PID is alive *and* that process's `/proc/<pid>/cmdline` contains the ownership marker `junior:<vm_id>` (passed to QEMU via `-name`). QMP is used for *control* (powerdown), not for the running determination — a booting builder may not answer QMP yet. This is the lean choice consistent with M0's recovery model; tightening to include QMP is a later option.
- **Run files are host-specific**, live under `run/` in the lab dir, and are **excluded from the portable set** (already documented in `PLAN.md`). They are regenerated/reconciled, never the source of truth.
- **Goldens are parsed into a `Golden` dataclass at the service boundary.** The manifest layer keeps `lab.goldens` as a raw list (M0 contract); `goldens.py` does `dict → Golden → mutate → dict` so `slots`/`management_vms` still round-trip verbatim.
- **Atomic seal**: finalize converts to `goldens/<slug>.qcow2.tmp` then `os.replace`, mirroring M0's manifest write — a crashed finalize never corrupts a prior golden.
- **Build-time networking**: a `nat` toggle adds a user-mode NIC for internet during install. Attaching the project inner network at build time is deferred (noted) — it needs the M2 socket/mcast wiring.
- **ISO handling**: `create_golden` copies the operator-provided install ISO into the lab's `isos/` (self-containment) and stores the lab-relative path. A browser upload UI is deferred; the API takes a server-side path (loopback tool, operator has the file on the host).

## File Structure (M1a)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/models.py` | Entity dataclasses. M1a adds `Golden` (+ `Hardware`, `QemuOpts`, `Builder`) with `from_dict`/`to_dict` and lifecycle constants. |
| `junior_sysadmin/runtime.py` | The Runtime port: `LaunchSpec`, `build_qemu_argv` (pure), `Runtime` Protocol, `QemuRuntime` (real subprocess/QMP/proc impl), `QmpError`. |
| `junior_sysadmin/sessions.py` | Host-specific run files, `allocate_vnc_display`, `start_session`/`stop_session`/`reconcile`/`is_running`/`cleanup_session`, `RunStatus`. |
| `junior_sysadmin/goldens.py` | Golden domain service: `create_golden`/`start_builder`/`stop_builder`/`finalize`/`delete_golden`/`clone_to_rebuild`/`golden_status`/`reconcile_all`; `GoldenError` family. |
| `junior_sysadmin/app.py` | (modify) inject `Runtime`, golden routes, startup reconcile sweep. |
| `junior_sysadmin/static/*` | (modify) goldens panel in the UI. |
| `tests/fakes.py` | `FakeRuntime` in-memory test double implementing the `Runtime` protocol. |
| `tests/test_*.py` | Unit tests (mock Runtime) + `tests/test_runtime_qemu.py` (gated real-QEMU smoke tests). |

---

## Task 1: Golden model

The `Golden` dataclass and its sub-structures, parsed/serialized at the service boundary so the manifest stays a generic container.

**Files:**
- Create: `junior_sysadmin/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py
from junior_sysadmin.models import (
    DRAFT,
    FINALIZING,
    READY,
    Builder,
    Golden,
    Hardware,
    QemuOpts,
)


def _draft_golden() -> Golden:
    return Golden(
        id="gld_01",
        name="WinXP Corp",
        slug="winxp-corp",
        state=DRAFT,
        generalized=False,
        disk=None,
        hardware=Hardware(ram_mb=512, cpu=1, display="1024x768"),
        qemu=QemuOpts(nic_model="rtl8139", disk_bus="ide", extra_args=[]),
        answer_template=None,
        builder=Builder(build_id="bld_01", disk="builds/bld_01/disk.qcow2",
                        install_iso="isos/winxp.iso", nat=False),
    )


def test_lifecycle_constants():
    assert (DRAFT, FINALIZING, READY) == ("draft", "finalizing", "ready")


def test_roundtrip_draft():
    g = _draft_golden()
    assert Golden.from_dict(g.to_dict()) == g


def test_roundtrip_ready_no_builder():
    g = Golden(
        id="gld_02", name="Win2003", slug="win2003", state=READY,
        generalized=True, disk="goldens/win2003.qcow2",
        hardware=Hardware(), qemu=QemuOpts(), answer_template=None, builder=None,
    )
    d = g.to_dict()
    assert d["disk"] == "goldens/win2003.qcow2"
    assert d["builder"] is None
    assert Golden.from_dict(d) == g


def test_defaults():
    hw = Hardware()
    assert (hw.ram_mb, hw.cpu, hw.display) == (512, 1, "1024x768")
    q = QemuOpts()
    assert (q.nic_model, q.disk_bus, q.extra_args) == ("rtl8139", "ide", [])


def test_answer_template_is_opaque_passthrough():
    g = _draft_golden()
    g.answer_template = {"mount_format": "floppy",
                         "files": [{"name": "sysprep.inf", "content": "x"}]}
    assert Golden.from_dict(g.to_dict()).answer_template == g.answer_template
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.models'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/models.py
"""Entity dataclasses parsed/serialized at the service boundary.

The manifest layer keeps lab.goldens/slots/management_vms as raw lists (M0
contract); services convert dict <-> dataclass here so domain logic is typed
while the manifest stays a generic, forward-compatible container.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Golden lifecycle states (PLAN.md: Golden image).
DRAFT = "draft"
FINALIZING = "finalizing"
READY = "ready"


@dataclass
class Hardware:
    ram_mb: int = 512
    cpu: int = 1
    display: str = "1024x768"

    def to_dict(self) -> dict:
        return {"ram_mb": self.ram_mb, "cpu": self.cpu, "display": self.display}

    @classmethod
    def from_dict(cls, d: dict) -> "Hardware":
        return cls(ram_mb=d["ram_mb"], cpu=d["cpu"], display=d["display"])


@dataclass
class QemuOpts:
    nic_model: str = "rtl8139"
    disk_bus: str = "ide"
    extra_args: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"nic_model": self.nic_model, "disk_bus": self.disk_bus,
                "extra_args": self.extra_args}

    @classmethod
    def from_dict(cls, d: dict) -> "QemuOpts":
        return cls(nic_model=d["nic_model"], disk_bus=d["disk_bus"],
                   extra_args=d.get("extra_args", []))


@dataclass
class Builder:
    build_id: str
    disk: str                      # lab-relative builds/<id>/disk.qcow2
    install_iso: str | None = None  # lab-relative isos/<file> or None
    nat: bool = False

    def to_dict(self) -> dict:
        return {"build_id": self.build_id, "disk": self.disk,
                "install_iso": self.install_iso, "nat": self.nat}

    @classmethod
    def from_dict(cls, d: dict) -> "Builder":
        return cls(build_id=d["build_id"], disk=d["disk"],
                   install_iso=d.get("install_iso"), nat=d.get("nat", False))


@dataclass
class Golden:
    id: str
    name: str
    slug: str
    state: str
    generalized: bool
    disk: str | None
    hardware: Hardware
    qemu: QemuOpts
    answer_template: dict | None = None  # opaque (PLAN.md: Answer Media), M2
    builder: Builder | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "state": self.state,
            "generalized": self.generalized,
            "disk": self.disk,
            "hardware": self.hardware.to_dict(),
            "qemu": self.qemu.to_dict(),
            "answer_template": self.answer_template,
            "builder": self.builder.to_dict() if self.builder else None,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Golden":
        return cls(
            id=d["id"],
            name=d["name"],
            slug=d["slug"],
            state=d["state"],
            generalized=d["generalized"],
            disk=d.get("disk"),
            hardware=Hardware.from_dict(d["hardware"]),
            qemu=QemuOpts.from_dict(d["qemu"]),
            answer_template=d.get("answer_template"),
            builder=Builder.from_dict(d["builder"]) if d.get("builder") else None,
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_models.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/models.py tests/test_models.py
git commit -m "feat: Golden model dataclasses (draft/finalizing/ready)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: QEMU argv builder + Runtime port interface

The pure `build_qemu_argv` (heavily tested) plus the `LaunchSpec` dataclass and the `Runtime` Protocol that the rest of the domain depends on. No real subprocess yet.

**Files:**
- Create: `junior_sysadmin/runtime.py`
- Test: `tests/test_runtime_argv.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_runtime_argv.py
from junior_sysadmin.runtime import LaunchSpec, build_qemu_argv


def _spec(**kw) -> LaunchSpec:
    base = dict(name="junior:gld_01", disk="/lab/builds/b/disk.qcow2",
                vnc_display=3, qmp_path="/lab/run/gld_01.qmp")
    base.update(kw)
    return LaunchSpec(**base)


def _pairs(argv):
    """Adjacent (flag, value) pairs for easy assertions."""
    return list(zip(argv, argv[1:]))


def test_core_argv():
    argv = build_qemu_argv(_spec())
    assert argv[0] == "qemu-system-x86_64"
    assert ("-name", "junior:gld_01") in _pairs(argv)
    assert ("-m", "512") in _pairs(argv)
    assert ("-smp", "1") in _pairs(argv)
    assert ("-vnc", "127.0.0.1:3") in _pairs(argv)
    assert ("-qmp", "unix:/lab/run/gld_01.qmp,server,nowait") in _pairs(argv)
    assert ("-vga", "std") in _pairs(argv)


def test_disk_uses_bus():
    argv = build_qemu_argv(_spec(disk_bus="ide"))
    assert ("-drive", "file=/lab/builds/b/disk.qcow2,if=ide,format=qcow2") in _pairs(argv)


def test_no_nic_by_default():
    argv = build_qemu_argv(_spec())
    assert ("-nic", "none") in _pairs(argv)
    assert "-netdev" not in argv


def test_nat_adds_user_nic():
    argv = build_qemu_argv(_spec(nat=True, nic_model="rtl8139"))
    assert ("-netdev", "user,id=net0") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=net0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_cd_iso_and_boot_order():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso"))
    assert ("-drive", "file=/lab/isos/winxp.iso,media=cdrom") in _pairs(argv)
    assert ("-boot", "order=dc") in _pairs(argv)


def test_accel_and_extra_args():
    argv = build_qemu_argv(_spec(accel="tcg", extra_args=["-no-reboot"]))
    assert ("-accel", "tcg") in _pairs(argv)
    assert argv[-1] == "-no-reboot"


def test_custom_binary():
    argv = build_qemu_argv(_spec(), qemu_binary="/opt/qemu")
    assert argv[0] == "/opt/qemu"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_runtime_argv.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.runtime'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/runtime.py
"""The Runtime port: the single seam between domain logic and external processes
(qemu-img, qemu-system, QMP, PID/cmdline inspection).

build_qemu_argv is pure and unit-tested directly. QemuRuntime is the real
implementation; tests use an in-memory FakeRuntime (tests/fakes.py). Domain code
depends only on the Runtime Protocol, never on subprocess directly.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass
class LaunchSpec:
    name: str                       # ownership marker, e.g. "junior:gld_01"
    disk: str                       # absolute path to the VM disk
    vnc_display: int                # QEMU VNC display N -> TCP 5900+N on loopback
    qmp_path: str                   # absolute path to the QMP unix socket
    disk_bus: str = "ide"
    nic_model: str = "rtl8139"
    ram_mb: int = 512
    cpu: int = 1
    cd_iso: str | None = None       # absolute path or None
    nat: bool = False               # build-time user-mode NIC (internet)
    accel: str | None = None        # e.g. "tcg"; None lets QEMU choose
    extra_args: list = field(default_factory=list)


def build_qemu_argv(spec: LaunchSpec, qemu_binary: str = "qemu-system-x86_64") -> list[str]:
    argv = [qemu_binary, "-name", spec.name, "-m", str(spec.ram_mb),
            "-smp", str(spec.cpu)]
    if spec.accel:
        argv += ["-accel", spec.accel]
    argv += ["-drive", f"file={spec.disk},if={spec.disk_bus},format=qcow2"]
    if spec.cd_iso:
        argv += ["-drive", f"file={spec.cd_iso},media=cdrom", "-boot", "order=dc"]
    if spec.nat:
        argv += ["-netdev", "user,id=net0",
                 "-device", f"{spec.nic_model},netdev=net0"]
    else:
        argv += ["-nic", "none"]
    argv += ["-vga", "std",
             "-vnc", f"127.0.0.1:{spec.vnc_display}",
             "-qmp", f"unix:{spec.qmp_path},server,nowait"]
    argv += list(spec.extra_args)
    return argv


class QmpError(Exception):
    pass


class Runtime(Protocol):
    """The external-process port. Implemented by QemuRuntime (real) and
    FakeRuntime (tests)."""

    def create_disk(self, path: Path, size_gb: int) -> None: ...
    def create_overlay(self, path: Path, backing: Path) -> None: ...
    def seal(self, src: Path, dst: Path) -> None: ...
    def launch(self, spec: LaunchSpec) -> int: ...
    def process_alive(self, pid: int) -> bool: ...
    def process_cmdline(self, pid: int) -> list[str] | None: ...
    def terminate(self, pid: int, force: bool = False) -> None: ...
    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict: ...


# QemuRuntime is implemented in the next task.
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_runtime_argv.py -v`
Expected: PASS (7 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/runtime.py tests/test_runtime_argv.py
git commit -m "feat: QEMU argv builder, LaunchSpec, and Runtime port interface

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: QemuRuntime real implementation

The concrete `Runtime` backed by `qemu-img`, `subprocess.Popen`, `/proc`, signals, and a one-shot QMP client. Unit-tested with the parts that don't require QEMU (proc inspection on the test process; QMP against an in-process unix-socket server). Real qemu-img/qemu-system are covered by the gated smoke tests in Task 12.

**Files:**
- Modify: `junior_sysadmin/runtime.py` (append `QemuRuntime`)
- Test: `tests/test_runtime_qemu_unit.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_runtime_qemu_unit.py
import json
import os
import socket
import threading

from junior_sysadmin.runtime import QemuRuntime, QmpError


def test_process_alive_and_cmdline_for_self():
    rt = QemuRuntime()
    me = os.getpid()
    assert rt.process_alive(me) is True
    cmd = rt.process_cmdline(me)
    assert cmd is not None and any("python" in part for part in cmd)


def test_process_alive_false_for_unused_pid():
    rt = QemuRuntime()
    # PID 0 is never a normal user process; process_alive must report False.
    assert rt.process_alive(0) is False


def test_process_cmdline_none_for_missing():
    rt = QemuRuntime()
    assert rt.process_cmdline(2_000_000_000) is None


def _serve_one_qmp(sock_path, script):
    """A minimal QMP server: greeting, then echo canned responses per command."""
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock_path))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        f = conn.makefile("rwb", buffering=0)
        f.write(b'{"QMP": {"version": {}, "capabilities": []}}\n')
        while True:
            line = f.readline()
            if not line:
                break
            msg = json.loads(line)
            resp = script.get(msg["execute"], {"return": {}})
            f.write((json.dumps(resp) + "\n").encode())
        conn.close()
        srv.close()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_qmp_execute_negotiates_and_returns(tmp_path):
    sock = tmp_path / "q.qmp"
    _serve_one_qmp(sock, {
        "qmp_capabilities": {"return": {}},
        "query-status": {"return": {"status": "running", "running": True}},
    })
    rt = QemuRuntime()
    resp = rt.qmp_execute(sock, "query-status")
    assert resp["return"]["status"] == "running"


def test_qmp_execute_raises_on_missing_socket(tmp_path):
    rt = QemuRuntime()
    import pytest
    with pytest.raises(QmpError):
        rt.qmp_execute(tmp_path / "nope.qmp", "query-status")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_runtime_qemu_unit.py -v`
Expected: FAIL — `ImportError: cannot import name 'QemuRuntime'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/runtime.py`)**

```python
class QemuRuntime:
    """Real Runtime backed by qemu-img, qemu-system, /proc, signals, and QMP."""

    def __init__(self, qemu_binary: str = "qemu-system-x86_64",
                 qemu_img: str = "qemu-img", qmp_timeout: float = 5.0) -> None:
        self.qemu_binary = qemu_binary
        self.qemu_img = qemu_img
        self.qmp_timeout = qmp_timeout

    # --- disk ops -------------------------------------------------------
    def create_disk(self, path: Path, size_gb: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.qemu_img, "create", "-f", "qcow2",
                        str(path), f"{size_gb}G"], check=True,
                       capture_output=True)

    def create_overlay(self, path: Path, backing: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.qemu_img, "create", "-f", "qcow2",
                        "-b", str(backing), "-F", "qcow2", str(path)],
                       check=True, capture_output=True)

    def seal(self, src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([self.qemu_img, "convert", "-O", "qcow2",
                        str(src), str(dst)], check=True, capture_output=True)

    # --- process ops ----------------------------------------------------
    def launch(self, spec: LaunchSpec) -> int:
        argv = build_qemu_argv(spec, self.qemu_binary)
        log = Path(spec.qmp_path).with_suffix(".log")
        log.parent.mkdir(parents=True, exist_ok=True)
        out = open(log, "ab")
        proc = subprocess.Popen(argv, stdout=out, stderr=out,
                                start_new_session=True)
        return proc.pid

    def process_alive(self, pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def process_cmdline(self, pid: int) -> list[str] | None:
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except (FileNotFoundError, ProcessLookupError):
            return None
        parts = raw.split(b"\x00")
        return [p.decode("utf-8", "replace") for p in parts if p]

    def terminate(self, pid: int, force: bool = False) -> None:
        if not self.process_alive(pid):
            return
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass

    # --- QMP ------------------------------------------------------------
    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict:
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(self.qmp_timeout)
            sock.connect(str(qmp_path))
        except OSError as exc:
            raise QmpError(f"QMP connect failed for {qmp_path}: {exc}") from exc
        try:
            f = sock.makefile("rwb", buffering=0)
            f.readline()  # greeting
            self._qmp_send(f, "qmp_capabilities")
            self._qmp_read(f)
            self._qmp_send(f, command, arguments)
            return self._qmp_read(f)
        finally:
            sock.close()

    @staticmethod
    def _qmp_send(f, command: str, arguments: dict | None = None) -> None:
        msg = {"execute": command}
        if arguments:
            msg["arguments"] = arguments
        f.write((json.dumps(msg) + "\n").encode())

    @staticmethod
    def _qmp_read(f) -> dict:
        while True:
            line = f.readline()
            if not line:
                raise QmpError("QMP connection closed unexpectedly")
            msg = json.loads(line)
            if "event" in msg:  # skip async events, wait for a return/error
                continue
            if "error" in msg:
                raise QmpError(str(msg["error"]))
            return msg
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_runtime_qemu_unit.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Run full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/runtime.py tests/test_runtime_qemu_unit.py
git commit -m "feat: QemuRuntime (qemu-img, subprocess, /proc, signals, QMP)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: FakeRuntime test double + sessions layer

`tests/fakes.py` provides an in-memory `Runtime` for all domain tests. `sessions.py` owns run files, VNC-display allocation, and the reconciliation mechanism.

**Files:**
- Create: `tests/fakes.py`, `junior_sysadmin/sessions.py`
- Test: `tests/test_sessions.py`

- [ ] **Step 1: Write the FakeRuntime double**

```python
# tests/fakes.py
"""In-memory Runtime double for domain tests. Implements the Runtime protocol
without touching real processes or qemu."""

from __future__ import annotations

from pathlib import Path


class FakeRuntime:
    def __init__(self) -> None:
        self.disks: dict[str, dict] = {}
        self.sealed: list[tuple[str, str]] = []
        self.launched: dict[int, object] = {}   # pid -> LaunchSpec
        self.alive: set[int] = set()
        self.qmp_calls: list[tuple[str, str]] = []
        self.terminated: list[tuple[int, bool]] = []
        self._next_pid = 1000

    def create_disk(self, path: Path, size_gb: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fake-qcow2")
        self.disks[str(path)] = {"size_gb": size_gb}

    def create_overlay(self, path: Path, backing: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fake-overlay")
        self.disks[str(path)] = {"backing": str(backing)}

    def seal(self, src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("fake-sealed")
        self.sealed.append((str(src), str(dst)))

    def launch(self, spec) -> int:
        pid = self._next_pid
        self._next_pid += 1
        self.launched[pid] = spec
        self.alive.add(pid)
        return pid

    def process_alive(self, pid: int) -> bool:
        return pid in self.alive

    def process_cmdline(self, pid: int) -> list[str] | None:
        spec = self.launched.get(pid)
        if spec is None or pid not in self.alive:
            return None
        return ["qemu-system-x86_64", "-name", spec.name]

    def terminate(self, pid: int, force: bool = False) -> None:
        self.terminated.append((pid, force))
        self.alive.discard(pid)

    def qmp_execute(self, qmp_path: Path, command: str,
                    arguments: dict | None = None) -> dict:
        self.qmp_calls.append((str(qmp_path), command))
        if command == "query-status":
            return {"return": {"status": "running", "running": True}}
        return {"return": {}}

    # test helper: simulate the process dying out from under us
    def kill(self, pid: int) -> None:
        self.alive.discard(pid)
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_sessions.py
from junior_sysadmin import sessions
from junior_sysadmin.runtime import LaunchSpec
from tests.fakes import FakeRuntime


def _spec(vm_id="gld_01"):
    return LaunchSpec(name=f"junior:{vm_id}", disk="/lab/builds/b/disk.qcow2",
                      vnc_display=0, qmp_path="")


def test_allocate_vnc_display_returns_free_port():
    d = sessions.allocate_vnc_display()
    assert isinstance(d, int) and d >= 1


def test_start_session_writes_run_file_and_launches(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    assert data["vm_id"] == "gld_01"
    assert data["pid"] in rt.alive
    assert data["marker"] == "junior:gld_01"
    assert data["vnc_port"] == 5900 + data["vnc_display"]
    assert (tmp_path / "run" / "gld_01.json").exists()
    # the launched spec got its display + qmp path filled in
    spec = rt.launched[data["pid"]]
    assert spec.vnc_display == data["vnc_display"]
    assert spec.qmp_path.endswith("run/gld_01.qmp")


def test_reconcile_running_when_alive_and_marker_matches(tmp_path):
    rt = FakeRuntime()
    sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.RUNNING
    assert sessions.is_running(tmp_path, "gld_01", rt) is True


def test_reconcile_stopped_and_cleans_when_process_gone(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    rt.kill(data["pid"])  # simulate crash
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "gld_01.json").exists()  # stale file cleaned


def test_reconcile_stopped_when_no_session(tmp_path):
    rt = FakeRuntime()
    assert sessions.reconcile(tmp_path, "ghost", rt) == sessions.RunStatus.STOPPED


def test_reconcile_stopped_when_cmdline_marker_mismatch(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    # PID alive but belongs to something else: drop our launch record.
    del rt.launched[data["pid"]]
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "gld_01.json").exists()


def test_stop_session_force_terminates_and_cleans(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    sessions.stop_session(tmp_path, "gld_01", rt, force=True)
    assert (data["pid"], True) in rt.terminated
    assert not (tmp_path / "run" / "gld_01.json").exists()


def test_stop_session_graceful_sends_powerdown(tmp_path):
    rt = FakeRuntime()
    sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    sessions.stop_session(tmp_path, "gld_01", rt, force=False)
    assert any(cmd == "system_powerdown" for _, cmd in rt.qmp_calls)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_sessions.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.sessions'`

- [ ] **Step 4: Write minimal implementation**

```python
# junior_sysadmin/sessions.py
"""Runtime sessions: host-specific run files + the single reconciliation
mechanism. A VM is "running" iff its recorded PID is alive AND that process's
cmdline carries the ownership marker. Run files live under <lab>/run/ and are
excluded from the portable set (PLAN.md: Lab Portability)."""

from __future__ import annotations

import json
import socket
from enum import Enum
from pathlib import Path

from .runtime import LaunchSpec, Runtime

RUN_DIRNAME = "run"


class RunStatus(str, Enum):
    RUNNING = "running"
    STOPPED = "stopped"


def run_dir(lab_root: Path) -> Path:
    return Path(lab_root) / RUN_DIRNAME


def session_file(lab_root: Path, vm_id: str) -> Path:
    return run_dir(lab_root) / f"{vm_id}.json"


def qmp_path(lab_root: Path, vm_id: str) -> Path:
    return run_dir(lab_root) / f"{vm_id}.qmp"


def read_session(lab_root: Path, vm_id: str) -> dict | None:
    path = session_file(lab_root, vm_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def cleanup_session(lab_root: Path, vm_id: str) -> None:
    for suffix in (".json", ".qmp", ".log"):
        (run_dir(lab_root) / f"{vm_id}{suffix}").unlink(missing_ok=True)


def _port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def allocate_vnc_display(start: int = 1, count: int = 64) -> int:
    """Return a VNC display N whose TCP port 5900+N is free on loopback."""
    for display in range(start, start + count):
        if _port_free(5900 + display):
            return display
    raise RuntimeError("no free VNC display in range")


def start_session(lab_root: Path, vm_id: str, spec: LaunchSpec,
                  runtime: Runtime) -> dict:
    run_dir(lab_root).mkdir(parents=True, exist_ok=True)
    display = allocate_vnc_display()
    spec.vnc_display = display
    spec.qmp_path = str(qmp_path(lab_root, vm_id).resolve())
    pid = runtime.launch(spec)
    data = {
        "vm_id": vm_id,
        "pid": pid,
        "marker": spec.name,
        "qmp": spec.qmp_path,
        "vnc_display": display,
        "vnc_port": 5900 + display,
        "disk": spec.disk,
    }
    session_file(lab_root, vm_id).write_text(json.dumps(data, indent=2) + "\n",
                                             encoding="utf-8")
    return data


def reconcile(lab_root: Path, vm_id: str, runtime: Runtime) -> RunStatus:
    s = read_session(lab_root, vm_id)
    if s is None:
        return RunStatus.STOPPED
    pid = s["pid"]
    if not runtime.process_alive(pid):
        cleanup_session(lab_root, vm_id)
        return RunStatus.STOPPED
    cmd = runtime.process_cmdline(pid)
    if not cmd or s["marker"] not in cmd:
        cleanup_session(lab_root, vm_id)
        return RunStatus.STOPPED
    return RunStatus.RUNNING


def is_running(lab_root: Path, vm_id: str, runtime: Runtime) -> bool:
    return reconcile(lab_root, vm_id, runtime) == RunStatus.RUNNING


def stop_session(lab_root: Path, vm_id: str, runtime: Runtime,
                 force: bool = False) -> None:
    s = read_session(lab_root, vm_id)
    if s is None:
        return
    if force:
        runtime.terminate(s["pid"], force=True)
        cleanup_session(lab_root, vm_id)
        return
    # Graceful: ask the guest to power down. The process lingers until the
    # guest shuts down; a later reconcile() cleans the run files once it exits.
    try:
        runtime.qmp_execute(Path(s["qmp"]), "system_powerdown")
    except Exception:
        pass
```

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_sessions.py -v`
Expected: PASS (8 passed)

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/sessions.py tests/fakes.py tests/test_sessions.py
git commit -m "feat: sessions layer (run files, VNC alloc, reconciliation) + FakeRuntime

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Goldens service — create

The first golden domain operation: create a draft golden with a blank builder disk, copy the install ISO into the lab, emit an event, and mirror to the index.

**Files:**
- Create: `junior_sysadmin/goldens.py`
- Test: `tests/test_goldens_create.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_goldens_create.py
import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.manifest import read_lab
from junior_sysadmin.models import DRAFT
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    return workspace, idx, iso


def test_create_golden_draft_with_builder_disk_and_iso(env):
    workspace, idx, iso = env
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    assert g.state == DRAFT
    assert g.slug == "winxp"
    assert g.disk is None
    assert g.generalized is False
    assert g.builder is not None

    root = workspace / "projects" / "corp-lab"
    # builder disk created under builds/<build_id>/
    assert (root / g.builder.disk).exists()
    # ISO copied into the lab's isos/ (self-containment), relative path stored
    assert g.builder.install_iso.startswith("isos/")
    assert (root / g.builder.install_iso).exists()
    # persisted in the manifest
    lab = read_lab(root)
    assert [Gd["id"] for Gd in lab.goldens] == [g.id]
    # event mirrored to the index
    assert any(e["operation"] == "golden.create" for e in idx.list_events())


def test_create_golden_requires_existing_project(env):
    workspace, idx, iso = env
    rt = FakeRuntime()
    with pytest.raises(projects.ProjectNotFoundError):
        goldens.create_golden(workspace, "nope", "X", iso, 10, idx, rt)


def test_create_golden_missing_iso_rejected(env):
    workspace, idx, _ = env
    rt = FakeRuntime()
    with pytest.raises(goldens.GoldenError):
        goldens.create_golden(workspace, "corp-lab", "X",
                              workspace / "no.iso", 10, idx, rt)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_goldens_create.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.goldens'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/goldens.py
"""Golden image domain service: the draft -> finalizing -> ready lifecycle on
top of the M0 manifest (source of truth) + events + index, driven through the
Runtime port. Goldens are parsed into Golden dataclasses at this boundary;
slots/management_vms stay raw in the manifest.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from . import paths, sessions
from .clock import utcnow_iso
from .events import Event, append_event
from .ids import new_id
from .index import Index
from .manifest import Lab, read_lab, write_lab
from .models import DRAFT, FINALIZING, READY, Builder, Golden, Hardware, QemuOpts
from .runtime import LaunchSpec, Runtime
from .slug import slugify


class GoldenError(Exception):
    pass


class GoldenNotFoundError(GoldenError):
    pass


class GoldenStateError(GoldenError):
    pass


def _load(workspace_root: Path, slug: str) -> tuple[Path, Lab, list[Golden]]:
    root = paths.lab_root(workspace_root, slug)
    if not (root / "lab.json").exists():
        from .projects import ProjectNotFoundError
        raise ProjectNotFoundError(slug)
    lab = read_lab(root)
    return root, lab, [Golden.from_dict(d) for d in lab.goldens]


def _save(root: Path, lab: Lab, goldens: list[Golden]) -> None:
    lab.goldens = [g.to_dict() for g in goldens]
    write_lab(root, lab)


def _find(goldens: list[Golden], golden_id: str) -> Golden:
    for g in goldens:
        if g.id == golden_id:
            return g
    raise GoldenNotFoundError(golden_id)


def _emit(root: Path, slug: str, index: Index, golden_id: str, operation: str,
          message: str, *, severity: str = "info", status: str = "ok",
          affected: list | None = None, now: str | None = None) -> None:
    event = Event(
        id=new_id("evt"), correlation_id=new_id("cor"),
        timestamp=now or utcnow_iso(), severity=severity, actor="operator",
        target_type="golden", target_id=golden_id, operation=operation,
        status=status, message=message, affected_artifacts=affected or [],
        preserved_artifacts=[], remediation=None,
    )
    append_event(root, event)
    index.ingest_event(slug, event)


def create_golden(workspace_root: Path, slug: str, name: str,
                  install_iso_source: Path, disk_size_gb: int, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> Golden:
    root, lab, goldens = _load(workspace_root, slug)
    install_iso_source = Path(install_iso_source)
    if not install_iso_source.exists():
        raise GoldenError(f"install ISO not found: {install_iso_source}")

    gid = new_id("gld")
    build_id = new_id("bld")
    gslug = slugify(name)

    # Copy the ISO into the lab for self-containment; store the relative path.
    iso_rel = f"isos/{install_iso_source.name}"
    iso_dst = root / iso_rel
    iso_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(install_iso_source, iso_dst)

    builder_rel = f"builds/{build_id}/disk.qcow2"
    runtime.create_disk(root / builder_rel, disk_size_gb)

    golden = Golden(
        id=gid, name=name, slug=gslug, state=DRAFT, generalized=False,
        disk=None, hardware=Hardware(), qemu=QemuOpts(), answer_template=None,
        builder=Builder(build_id=build_id, disk=builder_rel,
                        install_iso=iso_rel, nat=False),
    )
    goldens.append(golden)
    _save(root, lab, goldens)
    _emit(root, slug, index, gid, "golden.create",
          f"Created golden {gslug}", affected=[builder_rel, iso_rel],
          now=now_iso)
    return golden
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_goldens_create.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py tests/test_goldens_create.py
git commit -m "feat: goldens service - create draft golden with builder disk

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: Goldens service — start/stop builder + status

Boot the builder VM over its disk (install ISO as CD, VNC + QMP), reconcile status, and stop it.

**Files:**
- Modify: `junior_sysadmin/goldens.py`
- Test: `tests/test_goldens_builder.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_goldens_builder.py
import pytest

from junior_sysadmin import goldens, projects, sessions
from junior_sysadmin.index import Index
from junior_sysadmin.models import DRAFT
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    return workspace, idx, rt, g


def test_start_builder_launches_with_cd_and_marker(env):
    workspace, idx, rt, g = env
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    assert session["vnc_port"] >= 5901
    spec = rt.launched[session["pid"]]
    assert spec.name == f"junior:{g.id}"
    assert spec.cd_iso.endswith("winxp.iso")          # install ISO mounted
    assert spec.disk.endswith(g.builder.disk)         # builder disk
    assert goldens.golden_status(workspace, "corp-lab", g.id, rt)["running"] is True
    assert any(e["operation"] == "golden.builder.start" for e in idx.list_events())


def test_start_builder_idempotent_when_already_running(env):
    workspace, idx, rt, g = env
    s1 = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    s2 = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    assert s1["pid"] == s2["pid"]            # no second launch
    assert len(rt.launched) == 1


def test_start_builder_rejects_non_draft(env):
    workspace, idx, rt, g = env
    # Force the golden out of draft to simulate a ready image.
    root, lab, gs = goldens._load(workspace, "corp-lab")
    gs[0].state = "ready"
    goldens._save(root, lab, gs)
    with pytest.raises(goldens.GoldenStateError):
        goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)


def test_stop_builder_force_terminates(env):
    workspace, idx, rt, g = env
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    goldens.stop_builder(workspace, "corp-lab", g.id, idx, rt, force=True)
    assert (session["pid"], True) in rt.terminated
    assert goldens.golden_status(workspace, "corp-lab", g.id, rt)["running"] is False


def test_golden_status_for_stopped(env):
    workspace, idx, rt, g = env
    st = goldens.golden_status(workspace, "corp-lab", g.id, rt)
    assert st["state"] == DRAFT
    assert st["running"] is False
    assert st["session"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_goldens_builder.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.goldens' has no attribute 'start_builder'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/goldens.py`)**

```python
def start_builder(workspace_root: Path, slug: str, golden_id: str, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> dict:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if g.state != DRAFT or g.builder is None:
        raise GoldenStateError(f"golden {golden_id} is not a draft builder")
    # Reconcile first: if it's already running, return the existing session.
    existing = sessions.read_session(root, golden_id)
    if existing and sessions.is_running(root, golden_id, runtime):
        return existing

    cd = str((root / g.builder.install_iso).resolve()) if g.builder.install_iso else None
    spec = LaunchSpec(
        name=f"junior:{golden_id}",
        disk=str((root / g.builder.disk).resolve()),
        vnc_display=0, qmp_path="",
        disk_bus=g.qemu.disk_bus, nic_model=g.qemu.nic_model,
        ram_mb=g.hardware.ram_mb, cpu=g.hardware.cpu,
        cd_iso=cd, nat=g.builder.nat, extra_args=list(g.qemu.extra_args),
    )
    session = sessions.start_session(root, golden_id, spec, runtime)
    _emit(root, slug, index, golden_id, "golden.builder.start",
          f"Started builder for {g.slug} (VNC 127.0.0.1:{session['vnc_port']})",
          now=now_iso)
    return session


def stop_builder(workspace_root: Path, slug: str, golden_id: str, index: Index,
                 runtime: Runtime, force: bool = False,
                 now_iso: str | None = None) -> None:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    sessions.stop_session(root, golden_id, runtime, force=force)
    _emit(root, slug, index, golden_id, "golden.builder.stop",
          f"Stopped builder for {g.slug} (force={force})",
          severity="warning" if force else "info", now=now_iso)


def golden_status(workspace_root: Path, slug: str, golden_id: str,
                  runtime: Runtime) -> dict:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    running = sessions.is_running(root, golden_id, runtime)
    session = sessions.read_session(root, golden_id) if running else None
    return {**g.to_dict(), "running": running, "session": session}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_goldens_builder.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py tests/test_goldens_builder.py
git commit -m "feat: goldens service - start/stop builder + status

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7: Goldens service — finalize (seal)

Seal the builder disk into an immutable golden, with the atomic temp-then-replace pattern and a clean failure path.

**Files:**
- Modify: `junior_sysadmin/goldens.py`
- Test: `tests/test_goldens_finalize.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_goldens_finalize.py
import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.models import READY
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    return workspace, idx, rt, g


def test_finalize_requires_confirmation(env):
    workspace, idx, rt, g = env
    with pytest.raises(goldens.GoldenStateError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=False)


def test_finalize_blocked_while_builder_running(env):
    workspace, idx, rt, g = env
    goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    with pytest.raises(goldens.GoldenStateError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=True)


def test_finalize_seals_and_marks_ready(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    builder_disk = root / g.builder.disk
    out = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                           confirm_generalized=True)
    assert out.state == READY
    assert out.generalized is True
    assert out.disk == "goldens/winxp.qcow2"
    assert out.builder is None
    assert (root / "goldens" / "winxp.qcow2").exists()       # sealed file
    assert not builder_disk.exists()                          # builder removed
    assert rt.sealed and rt.sealed[-1][1].endswith("goldens/winxp.qcow2")
    assert any(e["operation"] == "golden.finalize" for e in idx.list_events())


def test_finalize_failure_reverts_to_draft_and_keeps_builder(env, monkeypatch):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"

    def boom(src, dst):
        raise RuntimeError("convert failed")

    monkeypatch.setattr(rt, "seal", boom)
    with pytest.raises(RuntimeError):
        goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                         confirm_generalized=True)
    # reverted to draft, builder disk preserved, no partial sealed file
    root2, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs[0].state == "draft"
    assert (root / g.builder.disk).exists()
    assert not (root / "goldens" / "winxp.qcow2").exists()
    assert not (root / "goldens" / "winxp.qcow2.tmp").exists()
    assert any(e["status"] == "error" for e in idx.list_events())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_goldens_finalize.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.goldens' has no attribute 'finalize'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/goldens.py`)**

Add `import os` to the imports at the top of the file (next to `import shutil`), then append:

```python
def finalize(workspace_root: Path, slug: str, golden_id: str, index: Index,
             runtime: Runtime, confirm_generalized: bool,
             now_iso: str | None = None) -> Golden:
    if not confirm_generalized:
        raise GoldenStateError(
            "finalize requires confirmation the image is sysprepped/generalized")
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if g.state != DRAFT or g.builder is None:
        raise GoldenStateError(f"golden {golden_id} is not a draft to finalize")
    if sessions.is_running(root, golden_id, runtime):
        raise GoldenStateError("stop the builder before finalizing")

    builder_disk = root / g.builder.disk
    build_id = g.builder.build_id
    sealed_rel = f"goldens/{g.slug}.qcow2"
    sealed_abs = root / sealed_rel
    tmp_abs = sealed_abs.with_name(sealed_abs.name + ".tmp")

    g.state = FINALIZING
    _save(root, lab, gs)
    try:
        runtime.seal(builder_disk, tmp_abs)
        os.replace(tmp_abs, sealed_abs)
    except BaseException:
        tmp_abs.unlink(missing_ok=True)
        g.state = DRAFT
        _save(root, lab, gs)
        _emit(root, slug, index, golden_id, "golden.finalize",
              f"Finalize failed for {g.slug}; reverted to draft",
              severity="error", status="error", now=now_iso)
        raise

    g.state = READY
    g.generalized = True
    g.disk = sealed_rel
    g.builder = None
    _save(root, lab, gs)
    shutil.rmtree(root / "builds" / build_id, ignore_errors=True)
    _emit(root, slug, index, golden_id, "golden.finalize",
          f"Sealed golden {g.slug}", affected=[sealed_rel], now=now_iso)
    return g
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_goldens_finalize.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py tests/test_goldens_finalize.py
git commit -m "feat: goldens service - finalize/seal with atomic swap + revert

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8: Goldens service — delete + clone-to-rebuild

Delete a golden (draft or ready) removing its artifacts, and clone a ready golden into a fresh draft builder for editing.

**Files:**
- Modify: `junior_sysadmin/goldens.py`
- Test: `tests/test_goldens_delete_clone.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_goldens_delete_clone.py
import pytest

from junior_sysadmin import goldens, projects
from junior_sysadmin.index import Index
from junior_sysadmin.models import DRAFT, READY
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    return workspace, idx, rt, g


def test_delete_draft_removes_builder_dir(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    assert (root / g.builder.disk).exists()
    goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)
    assert not (root / "builds" / g.builder.build_id).exists()
    _, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs == []
    assert any(e["operation"] == "golden.delete" for e in idx.list_events())


def test_delete_blocked_while_running(env):
    workspace, idx, rt, g = env
    goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    with pytest.raises(goldens.GoldenStateError):
        goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)


def test_delete_ready_removes_sealed_disk(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    assert (root / ready.disk).exists()
    goldens.delete_golden(workspace, "corp-lab", g.id, idx, rt)
    assert not (root / ready.disk).exists()
    _, lab, gs = goldens._load(workspace, "corp-lab")
    assert gs == []


def test_clone_to_rebuild_from_ready(env):
    workspace, idx, rt, g = env
    root = workspace / "projects" / "corp-lab"
    ready = goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                             confirm_generalized=True)
    clone = goldens.clone_to_rebuild(workspace, "corp-lab", ready.id,
                                     "WinXP v2", idx, rt)
    assert clone.id != ready.id
    assert clone.state == DRAFT
    assert clone.builder is not None
    assert (root / clone.builder.disk).exists()          # copied builder disk
    assert clone.builder.install_iso is None             # clone has no installer
    # source golden untouched
    _, lab, gs = goldens._load(workspace, "corp-lab")
    src = next(x for x in gs if x.id == ready.id)
    assert src.state == READY and (root / src.disk).exists()
    assert any(e["operation"] == "golden.clone" for e in idx.list_events())


def test_clone_requires_ready_source(env):
    workspace, idx, rt, g = env
    with pytest.raises(goldens.GoldenStateError):
        goldens.clone_to_rebuild(workspace, "corp-lab", g.id, "X", idx, rt)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_goldens_delete_clone.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.goldens' has no attribute 'delete_golden'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/goldens.py`)**

```python
def delete_golden(workspace_root: Path, slug: str, golden_id: str, index: Index,
                  runtime: Runtime, now_iso: str | None = None) -> None:
    root, lab, gs = _load(workspace_root, slug)
    g = _find(gs, golden_id)
    if sessions.is_running(root, golden_id, runtime):
        raise GoldenStateError("stop the builder before deleting")
    affected = []
    if g.builder is not None:
        shutil.rmtree(root / "builds" / g.builder.build_id, ignore_errors=True)
        affected.append(f"builds/{g.builder.build_id}")
    if g.disk is not None:
        (root / g.disk).unlink(missing_ok=True)
        affected.append(g.disk)
    gs = [x for x in gs if x.id != golden_id]
    _save(root, lab, gs)
    _emit(root, slug, index, golden_id, "golden.delete",
          f"Deleted golden {g.slug}", severity="warning", affected=affected,
          now=now_iso)


def clone_to_rebuild(workspace_root: Path, slug: str, golden_id: str,
                     new_name: str, index: Index, runtime: Runtime,
                     now_iso: str | None = None) -> Golden:
    root, lab, gs = _load(workspace_root, slug)
    src = _find(gs, golden_id)
    if src.state != READY or src.disk is None:
        raise GoldenStateError("can only clone a ready golden")

    gid = new_id("gld")
    build_id = new_id("bld")
    builder_rel = f"builds/{build_id}/disk.qcow2"
    # A convert produces a standalone copy of the sealed disk to edit.
    runtime.seal(root / src.disk, root / builder_rel)

    clone = Golden(
        id=gid, name=new_name, slug=slugify(new_name), state=DRAFT,
        generalized=False, disk=None,
        hardware=Hardware(ram_mb=src.hardware.ram_mb, cpu=src.hardware.cpu,
                          display=src.hardware.display),
        qemu=QemuOpts(nic_model=src.qemu.nic_model, disk_bus=src.qemu.disk_bus,
                      extra_args=list(src.qemu.extra_args)),
        answer_template=src.answer_template,
        builder=Builder(build_id=build_id, disk=builder_rel,
                        install_iso=None, nat=False),
    )
    gs.append(clone)
    _save(root, lab, gs)
    _emit(root, slug, index, gid, "golden.clone",
          f"Cloned {src.slug} -> {clone.slug} for rebuild",
          affected=[builder_rel], now=now_iso)
    return clone
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_goldens_delete_clone.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py tests/test_goldens_delete_clone.py
git commit -m "feat: goldens service - delete and clone-to-rebuild

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9: Goldens reconcile-all (startup sweep)

A helper that reconciles every draft golden's builder session across all labs, so a crashed builder never shows as running after a restart.

**Files:**
- Modify: `junior_sysadmin/goldens.py`
- Test: `tests/test_goldens_reconcile.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_goldens_reconcile.py
from junior_sysadmin import goldens, projects, sessions
from junior_sysadmin.index import Index
from tests.fakes import FakeRuntime


def test_reconcile_all_cleans_stale_builder_sessions(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    session = goldens.start_builder(workspace, "corp-lab", g.id, idx, rt)
    root = workspace / "projects" / "corp-lab"
    assert (root / "run" / f"{g.id}.json").exists()

    rt.kill(session["pid"])                 # simulate a crash before restart
    goldens.reconcile_all(workspace, rt)    # startup sweep

    assert not (root / "run" / f"{g.id}.json").exists()
    assert sessions.is_running(root, g.id, rt) is False


def test_reconcile_all_tolerates_empty_workspace(tmp_path):
    rt = FakeRuntime()
    goldens.reconcile_all(tmp_path / "workspace", rt)  # no projects dir -> no error
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_goldens_reconcile.py -v`
Expected: FAIL — `AttributeError: module 'junior_sysadmin.goldens' has no attribute 'reconcile_all'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/goldens.py`)**

```python
def reconcile_all(workspace_root: Path, runtime: Runtime) -> None:
    """Reconcile every golden's builder session across all labs (startup sweep).
    Cleans stale run files for builders that died while the app was down."""
    projects_dir = Path(workspace_root) / "projects"
    if not projects_dir.exists():
        return
    for lab_json in sorted(projects_dir.glob("*/lab.json")):
        root = lab_json.parent
        lab = read_lab(root)
        for d in lab.goldens:
            sessions.reconcile(root, d["id"], runtime)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_goldens_reconcile.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/goldens.py tests/test_goldens_reconcile.py
git commit -m "feat: goldens reconcile_all startup sweep

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 10: FastAPI golden routes + Runtime injection

Wire the golden service into the HTTP layer, inject a `Runtime` (real in production, fake in tests), and reconcile builders on startup.

**Files:**
- Modify: `junior_sysadmin/app.py`
- Test: `tests/test_app_goldens.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_app_goldens.py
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
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    return client, rt, str(iso)


def _create(client, iso, name="WinXP"):
    return client.post("/api/projects/corp-lab/goldens",
                       json={"name": name, "install_iso": iso,
                             "disk_size_gb": 10})


def test_create_and_list_goldens(ctx):
    client, rt, iso = ctx
    r = _create(client, iso)
    assert r.status_code == 201
    gid = r.json()["id"]
    assert r.json()["state"] == "draft"

    r = client.get("/api/projects/corp-lab/goldens")
    assert r.status_code == 200
    assert [g["id"] for g in r.json()] == [gid]
    assert r.json()[0]["running"] is False


def test_create_golden_missing_project_404(ctx):
    client, rt, iso = ctx
    r = client.post("/api/projects/nope/goldens",
                    json={"name": "X", "install_iso": iso, "disk_size_gb": 10})
    assert r.status_code == 404


def test_create_golden_missing_iso_400(ctx):
    client, rt, iso = ctx
    r = client.post("/api/projects/corp-lab/goldens",
                    json={"name": "X", "install_iso": "/no/such.iso",
                          "disk_size_gb": 10})
    assert r.status_code == 400


def test_start_stop_and_status(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/start")
    assert r.status_code == 200
    assert r.json()["vnc_port"] >= 5901

    r = client.get(f"/api/projects/corp-lab/goldens/{gid}")
    assert r.json()["running"] is True

    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/stop",
                    json={"force": True})
    assert r.status_code == 200
    assert client.get(f"/api/projects/corp-lab/goldens/{gid}").json()["running"] is False


def test_finalize_requires_confirmation_409(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                    json={"confirm_generalized": False})
    assert r.status_code == 409


def test_finalize_seals_to_ready(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                    json={"confirm_generalized": True})
    assert r.status_code == 200
    assert r.json()["state"] == "ready"
    assert r.json()["disk"] == "goldens/winxp.qcow2"


def test_delete_golden(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.delete(f"/api/projects/corp-lab/goldens/{gid}")
    assert r.status_code == 204
    assert client.get("/api/projects/corp-lab/goldens").json() == []


def test_clone_to_rebuild(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/clone",
                    json={"name": "WinXP v2"})
    assert r.status_code == 201
    assert r.json()["state"] == "draft"
    assert {g["state"] for g in client.get("/api/projects/corp-lab/goldens").json()} == {"ready", "draft"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_app_goldens.py -v`
Expected: FAIL — 404s / `TypeError` for `create_app(..., runtime=...)` (runtime kwarg not yet accepted)

- [ ] **Step 3: Write minimal implementation**

In `junior_sysadmin/app.py`, update the imports and the factory. Add to the imports near the top:

```python
from . import goldens, projects
from .config import Config
from .index import Index
from .runtime import QemuRuntime, Runtime
```

Add these Pydantic models next to `CreateProject`:

```python
class CreateGolden(BaseModel):
    name: str
    install_iso: str
    disk_size_gb: int = 20


class StopBuilder(BaseModel):
    force: bool = False


class FinalizeGolden(BaseModel):
    confirm_generalized: bool = False


class CloneGolden(BaseModel):
    name: str
```

Change the factory signature and startup to accept and use a `Runtime`:

```python
def create_app(config: Config, runtime: Runtime | None = None) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    runtime = runtime or QemuRuntime()
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    index = Index.open(config.db_path)
    index.rebuild(config.workspace_root)
    goldens.reconcile_all(config.workspace_root, runtime)
    app.state.config = config
    app.state.index = index
    app.state.runtime = runtime
```

(Keep all existing M0 project/event routes unchanged.) Then add the golden routes inside `create_app`, before the `@app.get("/")` route:

```python
    @app.get("/api/projects/{slug}/goldens")
    def list_goldens(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        from .manifest import read_lab
        lab = read_lab(config.workspace_root / "projects" / slug)
        return [goldens.golden_status(config.workspace_root, slug, d["id"], runtime)
                for d in lab.goldens]

    @app.post("/api/projects/{slug}/goldens", status_code=201)
    def create_golden(slug: str, body: CreateGolden) -> dict:
        try:
            g = goldens.create_golden(config.workspace_root, slug, body.name,
                                      Path(body.install_iso), body.disk_size_gb,
                                      index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return g.to_dict()

    @app.get("/api/projects/{slug}/goldens/{gid}")
    def get_golden(slug: str, gid: str) -> dict:
        try:
            return goldens.golden_status(config.workspace_root, slug, gid, runtime)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")

    @app.post("/api/projects/{slug}/goldens/{gid}/start")
    def start_builder(slug: str, gid: str) -> dict:
        try:
            return goldens.start_builder(config.workspace_root, slug, gid,
                                         index, runtime)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @app.post("/api/projects/{slug}/goldens/{gid}/stop")
    def stop_builder(slug: str, gid: str, body: StopBuilder) -> dict:
        try:
            goldens.stop_builder(config.workspace_root, slug, gid, index,
                                 runtime, force=body.force)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        return {"stopped": True}

    @app.post("/api/projects/{slug}/goldens/{gid}/finalize")
    def finalize_golden(slug: str, gid: str, body: FinalizeGolden) -> dict:
        try:
            g = goldens.finalize(config.workspace_root, slug, gid, index,
                                 runtime, confirm_generalized=body.confirm_generalized)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return g.to_dict()

    @app.post("/api/projects/{slug}/goldens/{gid}/clone", status_code=201)
    def clone_golden(slug: str, gid: str, body: CloneGolden) -> dict:
        try:
            g = goldens.clone_to_rebuild(config.workspace_root, slug, gid,
                                         body.name, index, runtime)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return g.to_dict()

    @app.delete("/api/projects/{slug}/goldens/{gid}", status_code=204)
    def delete_golden(slug: str, gid: str) -> None:
        try:
            goldens.delete_golden(config.workspace_root, slug, gid, index, runtime)
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
```

Ensure `from pathlib import Path` is already imported at the top of `app.py` (it is, from M0).

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_app_goldens.py -v`
Expected: PASS (9 passed)

- [ ] **Step 5: Run full suite (M0 routes must still pass)**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_app_goldens.py
git commit -m "feat: FastAPI golden routes with injected Runtime + startup reconcile

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 11: Real-QEMU gated smoke tests

A handful of integration tests that exercise the actual `QemuRuntime` against real `qemu-img`/`qemu-system`/QMP, auto-skipping when QEMU is absent. No Windows ISO needed — a blank disk + trivial boot verifies the plumbing.

**Files:**
- Create: `tests/test_runtime_qemu.py`

- [ ] **Step 1: Write the gated smoke tests**

```python
# tests/test_runtime_qemu.py
"""Real-QEMU smoke tests. Skipped automatically when qemu is not installed.
They verify the actual qemu-img / qemu-system / QMP / reconciliation plumbing
without needing a guest OS."""

import shutil
import subprocess
import time

import pytest

from junior_sysadmin import sessions
from junior_sysadmin.runtime import LaunchSpec, QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def test_create_disk_and_info(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)
    assert disk.exists()
    out = subprocess.run(["qemu-img", "info", str(disk)],
                         capture_output=True, text=True, check=True).stdout
    assert "qcow2" in out


def test_seal_produces_standalone_qcow2(tmp_path):
    rt = QemuRuntime()
    src = tmp_path / "src.qcow2"
    rt.create_disk(src, 1)
    dst = tmp_path / "sealed.qcow2"
    rt.seal(src, dst)
    assert dst.exists()
    out = subprocess.run(["qemu-img", "info", str(dst)],
                         capture_output=True, text=True, check=True).stdout
    assert "qcow2" in out


def test_launch_qmp_reconcile_and_stop(tmp_path):
    rt = QemuRuntime()
    disk = tmp_path / "d.qcow2"
    rt.create_disk(disk, 1)
    (tmp_path / "run").mkdir()

    spec = LaunchSpec(
        name="junior:smoke_01",
        disk=str(disk), vnc_display=0, qmp_path="",
        accel="tcg", extra_args=["-S"],   # tcg for portability; -S freezes CPU
    )
    session = sessions.start_session(tmp_path, "smoke_01", spec, rt)
    try:
        # Give QEMU a moment to create the QMP socket.
        deadline = time.time() + 10
        while not (tmp_path / "run" / "smoke_01.qmp").exists() and time.time() < deadline:
            time.sleep(0.1)

        # Reconciliation sees a real, owned, alive process.
        assert sessions.reconcile(tmp_path, "smoke_01", rt) == sessions.RunStatus.RUNNING

        # QMP responds.
        resp = rt.qmp_execute(tmp_path / "run" / "smoke_01.qmp", "query-status")
        assert "return" in resp
    finally:
        sessions.stop_session(tmp_path, "smoke_01", rt, force=True)

    # After force-stop, give the OS a moment, then reconcile -> stopped + cleaned.
    deadline = time.time() + 10
    while rt.process_alive(session["pid"]) and time.time() < deadline:
        time.sleep(0.1)
    assert sessions.reconcile(tmp_path, "smoke_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "smoke_01.json").exists()
```

- [ ] **Step 2: Run the smoke tests (QEMU is installed in this environment)**

Run: `.venv/bin/python -m pytest tests/test_runtime_qemu.py -v`
Expected: PASS (3 passed). If running where QEMU is absent: 3 skipped.

- [ ] **Step 3: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 4: Commit**

```bash
git add tests/test_runtime_qemu.py
git commit -m "test: gated real-QEMU smoke tests (disk, seal, launch/qmp/reconcile)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 12: Goldens UI

Add a goldens panel to the existing project UI: per selected project, list goldens with state + running status, create one, start/stop the builder (showing the VNC address), finalize (with the sysprep reminder + confirmation), clone, and delete. Verified manually.

**Files:**
- Modify: `junior_sysadmin/static/index.html`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/style.css`

- [ ] **Step 1: Add a goldens panel to `static/index.html`**

Insert this `<section>` after the existing Projects panel and before the Events panel:

```html
      <section class="panel">
        <h2 id="goldens-title">Goldens</h2>
        <p id="goldens-hint" class="muted">Select a project to manage goldens.</p>
        <form id="golden-form" class="inline-form hidden">
          <input id="golden-name" placeholder="Golden name" autocomplete="off" required />
          <input id="golden-iso" placeholder="Install ISO path (host)" autocomplete="off" required />
          <input id="golden-size" type="number" min="1" value="20" title="Disk GB" />
          <button type="submit">Create draft</button>
        </form>
        <ul id="goldens" class="list"></ul>
      </section>
```

Add `class="muted"` styling and a `.hidden` helper (Step 3). Make the projects-list click also select for goldens (Step 2).

- [ ] **Step 2: Extend `static/app.js`**

Append this to the existing `app.js` (it reuses the existing `api` object pattern; add the golden calls and a selected-project state):

```javascript
// --- goldens ---
let selectedSlug = null;

const goldenApi = {
  list: (slug) => fetch(`/api/projects/${slug}/goldens`).then((r) => r.json()),
  create: (slug, body) =>
    fetch(`/api/projects/${slug}/goldens`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  start: (slug, gid) => fetch(`/api/projects/${slug}/goldens/${gid}/start`, { method: "POST" }),
  stop: (slug, gid) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ force: true }),
    }),
  finalize: (slug, gid) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/finalize`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm_generalized: true }),
    }),
  clone: (slug, gid, name) =>
    fetch(`/api/projects/${slug}/goldens/${gid}/clone`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  remove: (slug, gid) => fetch(`/api/projects/${slug}/goldens/${gid}`, { method: "DELETE" }),
};

function selectProject(slug) {
  selectedSlug = slug;
  document.getElementById("goldens-title").textContent = `Goldens — ${slug}`;
  document.getElementById("goldens-hint").classList.add("hidden");
  document.getElementById("golden-form").classList.remove("hidden");
  refreshGoldens();
}

async function refreshGoldens() {
  if (!selectedSlug) return;
  const goldens = await goldenApi.list(selectedSlug);
  const ul = document.getElementById("goldens");
  ul.innerHTML = "";
  for (const g of goldens) {
    const li = document.createElement("li");
    const label = document.createElement("span");
    const where = g.running && g.session ? ` — VNC 127.0.0.1:${g.session.vnc_port}` : "";
    label.textContent = `${g.name} [${g.state}]${g.running ? " (running)" : ""}${where}`;
    const actions = document.createElement("span");
    const mk = (text, fn) => {
      const b = document.createElement("button");
      b.textContent = text;
      b.onclick = fn;
      return b;
    };
    if (g.state === "draft" && !g.running) {
      actions.append(mk("Start", async () => { await goldenApi.start(selectedSlug, g.id); refreshGoldens(); }));
      actions.append(mk("Finalize", async () => {
        if (confirm("Confirm the image is sysprepped/generalized (run sysprep /generalize /oobe /shutdown in the guest first). Seal now?")) {
          const r = await goldenApi.finalize(selectedSlug, g.id);
          if (!r.ok) alert((await r.json()).detail);
          refreshGoldens();
        }
      }));
    }
    if (g.running) actions.append(mk("Stop", async () => { await goldenApi.stop(selectedSlug, g.id); refreshGoldens(); }));
    if (g.state === "ready") actions.append(mk("Clone", async () => {
      const name = prompt("New golden name for the rebuild:");
      if (name) { await goldenApi.clone(selectedSlug, g.id, name); refreshGoldens(); }
    }));
    actions.append(mk("Delete", async () => {
      if (confirm(`Delete golden ${g.name}?`)) { await goldenApi.remove(selectedSlug, g.id); refreshGoldens(); }
    }));
    li.append(label, actions);
    ul.append(li);
  }
}

document.getElementById("golden-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!selectedSlug) return;
  const body = {
    name: document.getElementById("golden-name").value.trim(),
    install_iso: document.getElementById("golden-iso").value.trim(),
    disk_size_gb: Number(document.getElementById("golden-size").value) || 20,
  };
  if (!body.name || !body.install_iso) return;
  const r = await goldenApi.create(selectedSlug, body);
  if (!r.ok) alert((await r.json()).detail);
  document.getElementById("golden-name").value = "";
  refreshGoldens();
});
```

Then wire project selection: in the existing `refreshProjects()` loop, the project name's `onclick` currently calls `showEvents(p.slug, p.name)`. Change it to also select for goldens:

```javascript
    name.onclick = () => { showEvents(p.slug, p.name); selectProject(p.slug); };
```

- [ ] **Step 3: Add CSS helpers to `static/style.css`**

Append:

```css
.muted { color: #8888; }
.hidden { display: none; }
```

- [ ] **Step 4: Manual verification**

Use a temp workspace + a dummy ISO file, start the server, drive the golden lifecycle through the API (the UI calls the same endpoints), then clean up:

```bash
cd /home/trojo/fishtank/junior_sysadmin
printf 'dummy-iso-bytes' > /tmp/js_m1_test.iso
JR_WORKSPACE=/tmp/js_m1_ws JR_DB=/tmp/js_m1.db JR_PORT=8801 .venv/bin/python -m junior_sysadmin &
SERVER_PID=$!
sleep 2
curl -s -X POST localhost:8801/api/projects -H 'content-type: application/json' -d '{"name":"Demo"}' >/dev/null
echo "--- create golden ---"
GID=$(curl -s -X POST localhost:8801/api/projects/demo/goldens -H 'content-type: application/json' \
  -d '{"name":"WinXP","install_iso":"/tmp/js_m1_test.iso","disk_size_gb":1}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
echo "GID=$GID"
echo "--- list (draft) ---"; curl -s localhost:8801/api/projects/demo/goldens
echo; echo "--- finalize (real qemu-img convert) ---"
curl -s -X POST localhost:8801/api/projects/demo/goldens/$GID/finalize -H 'content-type: application/json' -d '{"confirm_generalized":true}'
echo; echo "--- list (ready) ---"; curl -s localhost:8801/api/projects/demo/goldens
echo; echo "--- sealed disk on disk ---"; ls -la /tmp/js_m1_ws/projects/demo/goldens/
echo "--- GET / (UI) ---"; curl -s -o /dev/null -w "%{http_code}\n" localhost:8801/
kill $SERVER_PID 2>/dev/null
rm -rf /tmp/js_m1_ws /tmp/js_m1.db /tmp/js_m1_test.iso
```

Expected: golden created in `draft`; finalize returns `state":"ready"` with `disk":"goldens/winxp.qcow2"`; the sealed `winxp.qcow2` exists in `goldens/`; `GET /` returns 200. (This exercises the real `QemuRuntime`: `qemu-img create` then `qemu-img convert`.) Then open `http://localhost:8801/` in a browser, click the project, and confirm the goldens panel renders with create/start/finalize/clone/delete controls.

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/static/index.html junior_sysadmin/static/app.js junior_sysadmin/static/style.css
git commit -m "feat: goldens panel in the UI (create/start/finalize/clone/delete)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Run the full suite (including gated real-QEMU tests)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass (M0 tests + new M1a tests + 3 real-QEMU smoke tests).

- [ ] **Confirm clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

M1 golden-build scope (PLAN.md *Golden Build Flow* + *Runtime Model*):

| Requirement | Task(s) |
|-------------|---------|
| Runtime port (qemu-img/qemu-system/QMP/PID), mockable | Task 2 (interface + argv), Task 3 (QemuRuntime), Task 4 (FakeRuntime) |
| Golden lifecycle draft→finalizing→ready (state model) | Task 1 (model), Task 5/7 (transitions) |
| Create draft + blank builder disk + install ISO (copied in) | Task 5 |
| Boot builder VM (disk + CD + VNC loopback + QMP), build-time NAT | Task 2 (argv), Task 6 (start_builder) |
| Runtime reconciliation (PID + cmdline marker), stale cleanup | Task 4 (sessions.reconcile), Task 9 (startup sweep) |
| Stop builder (graceful powerdown / force) | Task 4, Task 6 |
| Finalize/seal (qemu-img convert, atomic), delete builder on success, revert on failure | Task 7 |
| Confirmation gate (sysprepped/generalized) | Task 7, Task 10 (409), Task 12 (UI reminder) |
| Clone-to-rebuild | Task 8 |
| Delete golden (artifacts removed) | Task 8 |
| Events for every op, mirrored to index | Tasks 5–9 (`_emit`) |
| API + UI | Task 10 (routes), Task 12 (UI) |
| Real-QEMU verification | Task 11 (gated smoke tests) |
| Lab portability (relative paths, run/ excluded, ISO copied in) | Tasks 5 (iso copy, relative paths), 4 (run/ host-specific) |

**Deliberately deferred (noted, not in M1a):**
- In-browser VNC console multiplexer (JPEG-over-WS fan-out, screenshot/input API) → **M1b**.
- Build-time attach to the project *inner* network (only NAT in M1a) → needs M2 socket/mcast wiring.
- Slots, management VMs, answer-media generation → M2/M4.
- QMP-liveness as part of the running determination (M1a uses PID + cmdline marker) → later tightening.
- Browser ISO upload (API takes a server-side path) → later.
