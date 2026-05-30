"""Golden-image build runner.

A build is a one-off QEMU spawn that:
  1. Boots from the install ISO with the answer floppy/cdrom attached.
  2. Runs to completion — the answer file is expected to end with
     `sysprep -reseal -mini -quiet -forceshutdown` (or equivalent), so
     "VM powered itself off cleanly" is the ready signal.
  3. Gets its disk flattened + compressed into the goldens directory as
     v<next>.qcow2 alongside a v<next>.meta.json sidecar.

Builds queue single-file: only one runs at a time, against the predefined
`builder` VNC slot on the multiplexer. Queue + in-flight state survive
manager restarts.
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import os
import re
import secrets
import shlex
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from .config import (
    AppConfig,
    GoldenSpec,
    check_golden_misconfigured,
    install_iso_path,
    list_goldens,
)


# --- timestamp helper ---------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- path helpers -------------------------------------------------------

_BUILD_FILE_RE = re.compile(r"^build_([A-Za-z0-9_-]+)_v(\d+)\.qcow2$")


@dataclasses.dataclass
class BuildPaths:
    disk: Path
    pid: Path
    qmp: Path
    log: Path


def build_paths(cfg: AppConfig, golden_name: str, version: int) -> BuildPaths:
    wd = cfg.builder.workdir
    stem = f"build_{golden_name}_v{version}"
    return BuildPaths(
        disk=wd / f"{stem}.qcow2",
        pid=wd / f"{stem}.pid",
        qmp=wd / f"{stem}.qmp",
        log=wd / f"{stem}.log",
    )


def next_version(cfg: AppConfig, golden_name: str) -> int:
    versions = list_goldens(cfg).get(golden_name, [])
    return (max(versions) + 1) if versions else 1


# --- qemu argv for a build run ------------------------------------------

def build_qemu_argv(
    cfg: AppConfig,
    golden: GoldenSpec,
    paths: BuildPaths,
    version: int,
) -> list[str]:
    spec = golden.install
    bdr = cfg.builder
    iso = install_iso_path(cfg, spec)

    argv: list[str] = [
        cfg.defaults.qemu_binary,
        "-name", f"build_{golden.name}_v{version}",
        "-accel", "kvm",
        "-cpu", "host",
        "-m", spec.hardware.ram,
        "-smp", str(spec.hardware.cpus),
        "-vga", "vmware",
        "-device", "piix3-usb-uhci,id=usb0",
        "-device", "usb-tablet,bus=usb0.0",
        "-drive", f"file={paths.disk},if=ide,format=qcow2",
        "-drive", f"file={iso},media=cdrom,readonly=on,if=ide",
        "-boot", "order=dc",
    ]

    if spec.answer.type == "floppy":
        argv += [
            "-drive",
            f"file={spec.answer.path},if=floppy,readonly=on,format=raw",
        ]
    else:
        argv += [
            "-drive",
            f"file={spec.answer.path},media=cdrom,readonly=on,if=ide",
        ]

    argv += [
        "-netdev", "user,id=net0,restrict=on",
        "-device", "rtl8139,netdev=net0",
        "-object", f"secret,id=vncpw,data={bdr.vnc.password},format=raw",
        "-vnc", f"{bdr.vnc.host}:{bdr.vnc.display},password-secret=vncpw",
        "-qmp", f"unix:{paths.qmp},server,nowait",
        "-pidfile", str(paths.pid),
        "-daemonize",
    ]
    return argv


def render_build_command(argv: list[str]) -> str:
    return " \\\n    ".join(shlex.quote(a) for a in argv)


# --- BuildState ---------------------------------------------------------

@dataclasses.dataclass
class BuildState:
    id: str
    golden_name: str
    queued_at: str
    target_version: Optional[int] = None
    phase: str = "queued"          # queued | starting | installing | minting | done | error | aborted
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    error: Optional[str] = None
    pid: Optional[int] = None
    events: list[dict] = dataclasses.field(default_factory=list)
    subscribers: list[asyncio.Queue] = dataclasses.field(default_factory=list)

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "golden_name": self.golden_name,
            "queued_at": self.queued_at,
            "target_version": self.target_version,
            "phase": self.phase,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "error": self.error,
            "pid": self.pid,
        }


# --- BuildManager -------------------------------------------------------

class BuildManager:
    """Owns the build queue + worker loop. One instance per process."""

    def __init__(self, cfg_getter):
        # cfg_getter is a callable so we always see the latest reloaded config
        self._cfg_getter = cfg_getter
        self.queue: list[BuildState] = []
        self.recent: list[BuildState] = []     # finished/errored, kept for UI
        self._wake = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()

    @property
    def cfg(self) -> AppConfig:
        return self._cfg_getter()

    # --- lifecycle ------------------------------------------------------

    async def start(self) -> None:
        if self.cfg.builder is None:
            return
        self.cfg.builder.workdir.mkdir(parents=True, exist_ok=True)
        self._rehydrate_queue()
        self._reattach_inflight()
        self._task = asyncio.create_task(self._worker(), name="builder-worker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    # --- queue persistence ---------------------------------------------

    def _queue_file(self) -> Path:
        return self.cfg.builder.workdir / "queue.jsonl"

    def _persist_queue(self) -> None:
        path = self._queue_file()
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w") as f:
            for b in self.queue:
                if b.phase == "queued":
                    f.write(json.dumps({
                        "id": b.id,
                        "golden_name": b.golden_name,
                        "queued_at": b.queued_at,
                    }) + "\n")
        tmp.replace(path)

    def _rehydrate_queue(self) -> None:
        path = self._queue_file()
        if not path.exists():
            return
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self.queue.append(BuildState(
                    id=obj["id"],
                    golden_name=obj["golden_name"],
                    queued_at=obj.get("queued_at", _now()),
                ))

    # --- reattachment ---------------------------------------------------

    def _reattach_inflight(self) -> None:
        wd = self.cfg.builder.workdir
        if not wd.exists():
            return
        for disk in wd.glob("build_*.qcow2"):
            m = _BUILD_FILE_RE.match(disk.name)
            if not m:
                continue
            golden_name, version = m.group(1), int(m.group(2))
            paths = build_paths(self.cfg, golden_name, version)
            pid = _read_pid(paths.pid)
            if pid is not None and _is_pid_alive(pid):
                bs = BuildState(
                    id=f"reattached-{golden_name}-v{version}",
                    golden_name=golden_name,
                    queued_at=_now(),
                    target_version=version,
                    phase="installing",
                    started_at=_now(),
                    pid=pid,
                )
                # Insert at the head so the worker picks it up first.
                self.queue.insert(0, bs)
            else:
                # Stale build artifacts — leave them so the operator can inspect.
                # We do unlink the pid/qmp so a future build can take the slot.
                for p in (paths.pid, paths.qmp):
                    try:
                        p.unlink()
                    except FileNotFoundError:
                        pass

    # --- public ops -----------------------------------------------------

    async def enqueue(self, golden_name: str) -> BuildState:
        if self.cfg.builder is None:
            raise RuntimeError("no builder configured")
        if not any(g.name == golden_name for g in self.cfg.goldens):
            raise KeyError(f"unknown golden: {golden_name}")
        bs = BuildState(
            id=secrets.token_hex(4),
            golden_name=golden_name,
            queued_at=_now(),
        )
        async with self._lock:
            self.queue.append(bs)
            self._persist_queue()
        self._wake.set()
        return bs

    def get(self, build_id: str) -> Optional[BuildState]:
        for b in self.queue:
            if b.id == build_id:
                return b
        for b in self.recent:
            if b.id == build_id:
                return b
        return None

    def list_builds(self) -> dict:
        return {
            "queue": [b.snapshot() for b in self.queue],
            "recent": [b.snapshot() for b in self.recent[-20:]],
        }

    async def cancel(self, build_id: str) -> bool:
        async with self._lock:
            for i, b in enumerate(self.queue):
                if b.id == build_id and b.phase == "queued":
                    b.phase = "aborted"
                    b.ended_at = _now()
                    self.queue.pop(i)
                    self.recent.append(b)
                    self._persist_queue()
                    return True
        return False

    async def abort(self, build_id: str) -> bool:
        bs = self.get(build_id)
        if not bs or bs.phase not in ("starting", "installing"):
            return False
        # bs.pid may not be set yet if the spawn hasn't returned — read the
        # pidfile as a fallback so Stop works during the spawn window too.
        pid = bs.pid
        if pid is None and bs.target_version is not None:
            paths = build_paths(self.cfg, bs.golden_name, bs.target_version)
            pid = _read_pid(paths.pid)
        bs.phase = "aborted"
        if pid:
            try:
                os.kill(pid, 15)
            except ProcessLookupError:
                return True
            for _ in range(10):
                await asyncio.sleep(0.5)
                if not _is_pid_alive(pid):
                    return True
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
        return True

    # --- event delivery -------------------------------------------------

    async def _emit(self, bs: BuildState, ev: dict) -> None:
        ev = {"ts": _now(), **ev}
        bs.events.append(ev)
        for q in list(bs.subscribers):
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                pass

    async def subscribe(self, build_id: str) -> AsyncIterator[dict]:
        bs = self.get(build_id)
        if bs is None:
            raise KeyError(build_id)
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        for ev in bs.events:
            try:
                q.put_nowait(ev)
            except asyncio.QueueFull:
                break
        bs.subscribers.append(q)
        try:
            while True:
                if bs.phase in ("done", "error", "aborted") and q.empty():
                    return
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=5.0)
                    yield ev
                except asyncio.TimeoutError:
                    yield {"event": "heartbeat", "ts": _now()}
        finally:
            try:
                bs.subscribers.remove(q)
            except ValueError:
                pass

    # --- worker loop ----------------------------------------------------

    async def _worker(self) -> None:
        while True:
            if not self.queue:
                self._wake.clear()
                await self._wake.wait()
                continue
            bs = self.queue[0]
            if bs.phase == "queued":
                bs.phase = "starting"
                bs.started_at = _now()
            try:
                await self._run_one(bs)
                bs.phase = "done"
            except asyncio.CancelledError:
                raise
            except Exception as e:
                if bs.phase != "aborted":
                    bs.phase = "error"
                bs.error = str(e)
                await self._emit(bs, {"phase": bs.phase, "message": str(e)})
            finally:
                bs.ended_at = _now()
                async with self._lock:
                    if self.queue and self.queue[0] is bs:
                        self.queue.pop(0)
                    self.recent.append(bs)
                    self._persist_queue()

    # --- the actual build ----------------------------------------------

    async def _run_one(self, bs: BuildState) -> None:
        cfg = self.cfg
        golden = next(g for g in cfg.goldens if g.name == bs.golden_name)

        reasons = check_golden_misconfigured(cfg, golden)
        if reasons:
            raise RuntimeError("misconfigured: " + "; ".join(reasons))

        if bs.target_version is None:
            bs.target_version = next_version(cfg, bs.golden_name)
        paths = build_paths(cfg, bs.golden_name, bs.target_version)

        await self._emit(bs, {
            "phase": "begin",
            "golden": bs.golden_name,
            "target_version": bs.target_version,
        })

        if bs.pid is None:
            # Fresh build (not a reattach). Set up disk + spawn qemu.
            cfg.builder.workdir.mkdir(parents=True, exist_ok=True)
            for stale in (paths.pid, paths.qmp):
                try:
                    stale.unlink()
                except FileNotFoundError:
                    pass
            await self._emit(bs, {
                "phase": "prepare",
                "detail": f"creating {paths.disk.name} ({golden.install.disk_size})",
            })
            await self._create_blank_disk(paths.disk, golden.install.disk_size)

            argv = build_qemu_argv(cfg, golden, paths, bs.target_version)
            await self._emit(bs, {
                "phase": "spawn",
                "detail": f"{argv[0]} ...",
                "argv": argv,
            })
            # Redirect to a log file rather than pipes: with -daemonize the
            # qemu child inherits stdout/stderr and never closes them, so
            # communicate() on a pipe would block forever.
            with open(paths.log, "wb") as log_fh:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    stdin=subprocess.DEVNULL,
                    stdout=log_fh,
                    stderr=log_fh,
                )
                rc = await proc.wait()
            if rc != 0:
                try:
                    msg = paths.log.read_text(errors="replace").strip()
                except OSError:
                    msg = ""
                raise RuntimeError(f"qemu spawn failed (rc={rc}): {msg}")

            bs.pid = _read_pid(paths.pid)
            if bs.pid is None:
                raise RuntimeError("qemu daemonized but no pidfile written")

            await self._emit(bs, {"phase": "spawned", "pid": bs.pid})

            await self._emit(bs, {
                "phase": "vnc",
                "viewer_hint": f"connect via the multiplexer 'builder' slot",
            })

        bs.phase = "installing"
        await self._emit(bs, {
            "phase": "installing",
            "detail": "waiting for VM to power off (sysprep /forceshutdown)",
        })

        await self._wait_for_exit(bs, paths.pid, golden.install.timeout)

        bs.phase = "minting"
        await self._emit(bs, {"phase": "minting", "detail": "qemu-img convert"})

        out_path = await self._mint(cfg, bs, paths, golden)

        await self._emit(bs, {
            "phase": "minted",
            "path": str(out_path),
            "version": bs.target_version,
        })

        # cleanup
        for p in (paths.disk, paths.pid, paths.qmp, paths.log):
            try:
                p.unlink()
            except FileNotFoundError:
                pass

        await self._emit(bs, {
            "phase": "done",
            "status": "minted",
            "golden": bs.golden_name,
            "version": bs.target_version,
        })

    # --- subroutines ----------------------------------------------------

    async def _create_blank_disk(self, path: Path, size: str) -> None:
        proc = await asyncio.create_subprocess_exec(
            "qemu-img", "create", "-f", "qcow2", str(path), size,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            msg = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"qemu-img create failed: {msg}")

    async def _wait_for_exit(self, bs: BuildState, pidfile: Path, timeout: int) -> None:
        deadline = time.monotonic() + timeout
        last_heartbeat = 0.0
        while time.monotonic() < deadline:
            if bs.phase == "aborted":
                raise RuntimeError("build aborted")
            pid = _read_pid(pidfile)
            if pid is None or not _is_pid_alive(pid):
                return
            now = time.monotonic()
            if now - last_heartbeat >= 30:
                await self._emit(bs, {"event": "still-installing",
                                       "elapsed_sec": int(now - (deadline - timeout))})
                last_heartbeat = now
            await asyncio.sleep(2.0)
        raise TimeoutError(f"build did not power off within {timeout}s")

    async def _mint(
        self,
        cfg: AppConfig,
        bs: BuildState,
        paths: BuildPaths,
        golden: GoldenSpec,
    ) -> Path:
        out_dir = cfg.paths.goldens / bs.golden_name
        out_dir.mkdir(parents=True, exist_ok=True)
        final = out_dir / f"v{bs.target_version}.qcow2"
        if final.exists():
            raise RuntimeError(f"refuse to overwrite existing golden: {final}")
        tmp = out_dir / f"v{bs.target_version}.qcow2.tmp"
        if tmp.exists():
            tmp.unlink()
        proc = await asyncio.create_subprocess_exec(
            "qemu-img", "convert", "-O", "qcow2", "-c",
            str(paths.disk), str(tmp),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            msg = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
            raise RuntimeError(f"qemu-img convert failed: {msg}")
        tmp.replace(final)
        os.chmod(final, 0o444)

        meta = {
            "name": bs.golden_name,
            "version": bs.target_version,
            "built_at": _now(),
            "iso": golden.install.iso,
            "iso_sha256": _sha256(install_iso_path(cfg, golden.install)),
            "answer_path": str(golden.install.answer.path),
            "answer_sha256": _sha256(golden.install.answer.path),
            "answer_type": golden.install.answer.type,
            "disk_size": golden.install.disk_size,
            "hardware": golden.install.hardware.model_dump(),
            "build_id": bs.id,
        }
        meta_path = out_dir / f"v{bs.target_version}.meta.json"
        with open(meta_path, "w") as f:
            json.dump(meta, f, indent=2)
        return final


# --- file helpers -------------------------------------------------------

def _read_pid(pidfile: Path) -> Optional[int]:
    try:
        return int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return None


def _is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False
    except OSError:
        return False


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""
