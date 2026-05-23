"""VM lifecycle: start, stop, restart, reload-from-golden.

Each public operation is an async generator that yields phase events and
finally returns the resulting status. The server streams these out as NDJSON
so the admin panel can show progress.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Awaitable, Callable

from .config import (
    AppConfig,
    VMConfig,
    golden_path,
    overlay_path,
    pidfile_path,
    qmp_socket_path,
)
from .qemu import QMP, build_qemu_argv, is_running


Event = dict[str, object]
EmitFn = Callable[[Event], Awaitable[None]]


_locks: dict[str, asyncio.Lock] = {}


def get_lock(name: str) -> asyncio.Lock:
    lock = _locks.get(name)
    if lock is None:
        lock = asyncio.Lock()
        _locks[name] = lock
    return lock


def lock_held(name: str) -> bool:
    lock = _locks.get(name)
    return lock is not None and lock.locked()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_event_log(cfg: AppConfig, entry: dict) -> None:
    entry = {"ts": _now(), **entry}
    try:
        cfg.events_log.parent.mkdir(parents=True, exist_ok=True)
        with open(cfg.events_log, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass


async def _stop(cfg: AppConfig, vm: VMConfig, emit: EmitFn) -> None:
    if not is_running(cfg, vm):
        await emit({"phase": "stop", "detail": "already stopped"})
        return

    await emit({"phase": "stop", "detail": "system_powerdown"})
    try:
        async with QMP(qmp_socket_path(cfg, vm)) as q:
            await q.command("system_powerdown")
    except Exception as e:
        await emit({"phase": "stop", "detail": f"powerdown failed: {e}"})

    grace = cfg.defaults.grace_period
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not is_running(cfg, vm):
            await emit({"phase": "stop", "detail": "graceful exit"})
            _cleanup_runtime_files(cfg, vm)
            return
        await asyncio.sleep(0.5)

    await emit({"phase": "stop", "detail": f"grace ({grace}s) elapsed; force quit"})
    try:
        async with QMP(qmp_socket_path(cfg, vm)) as q:
            await q.command("quit")
    except Exception:
        pid = _read_pid(cfg, vm)
        if pid:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if not is_running(cfg, vm):
            _cleanup_runtime_files(cfg, vm)
            return
        await asyncio.sleep(0.2)
    raise RuntimeError(f"{vm.name}: failed to stop within timeout")


def _read_pid(cfg: AppConfig, vm: VMConfig) -> int | None:
    try:
        return int(pidfile_path(cfg, vm).read_text().strip())
    except (OSError, ValueError):
        return None


def _cleanup_runtime_files(cfg: AppConfig, vm: VMConfig) -> None:
    for p in (qmp_socket_path(cfg, vm), pidfile_path(cfg, vm)):
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass


async def _start(cfg: AppConfig, vm: VMConfig, emit: EmitFn) -> None:
    if is_running(cfg, vm):
        await emit({"phase": "start", "detail": "already running"})
        return

    cfg.paths.run.mkdir(parents=True, exist_ok=True)
    cfg.paths.overlays.mkdir(parents=True, exist_ok=True)
    overlay = overlay_path(cfg, vm)
    if not overlay.exists():
        await emit({"phase": "start", "detail": "overlay missing — creating"})
        await _create_overlay(cfg, vm)

    argv = build_qemu_argv(cfg, vm)
    await emit({"phase": "start", "detail": f"spawning {argv[0]}"})

    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        msg = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"qemu spawn failed (rc={proc.returncode}): {msg}")

    deadline = time.monotonic() + cfg.defaults.ready_timeout
    while time.monotonic() < deadline:
        if is_running(cfg, vm):
            await emit({"phase": "start", "detail": "qmp responsive"})
            break
        await asyncio.sleep(0.1)
    else:
        raise RuntimeError(f"{vm.name}: qmp not responsive within timeout")


async def _create_overlay(cfg: AppConfig, vm: VMConfig) -> None:
    backing = golden_path(cfg, vm.golden)
    if not backing.exists():
        raise RuntimeError(f"golden missing: {backing}")
    target = overlay_path(cfg, vm)
    proc = await asyncio.create_subprocess_exec(
        "qemu-img", "create",
        "-f", "qcow2",
        "-F", "qcow2",
        "-b", str(backing.resolve()),
        str(target),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        msg = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"qemu-img create failed: {msg}")


async def _recreate_overlay(cfg: AppConfig, vm: VMConfig, emit: EmitFn) -> None:
    target = overlay_path(cfg, vm)
    await emit({"phase": "recreate_overlay", "detail": f"removing {target.name}"})
    try:
        target.unlink()
    except FileNotFoundError:
        pass
    backing = golden_path(cfg, vm.golden)
    await emit({
        "phase": "recreate_overlay",
        "detail": f"creating overlay backed by {backing.parent.name}/{backing.name}",
    })
    await _create_overlay(cfg, vm)


async def _stream(
    cfg: AppConfig,
    vm: VMConfig,
    op: str,
    steps: list[Callable[[AppConfig, VMConfig, EmitFn], Awaitable[None]]],
    final_status: str,
) -> AsyncIterator[Event]:
    queue: asyncio.Queue[Event | None] = asyncio.Queue()

    async def emit(ev: Event) -> None:
        await queue.put(ev)

    async def runner() -> Event:
        try:
            async with get_lock(vm.name):
                await emit({"op": op, "phase": "begin"})
                append_event_log(cfg, {"vm": vm.name, "op": op, "event": "begin"})
                for step in steps:
                    await step(cfg, vm, emit)
                append_event_log(cfg, {"vm": vm.name, "op": op, "event": "done"})
                return {"op": op, "phase": "done", "status": final_status}
        except Exception as e:
            append_event_log(cfg, {"vm": vm.name, "op": op, "event": "error", "message": str(e)})
            return {"op": op, "phase": "error", "message": str(e)}

    task = asyncio.create_task(runner())

    async def heartbeats() -> None:
        try:
            while True:
                await asyncio.sleep(5)
                await queue.put({"event": "heartbeat", "ts": _now()})
        except asyncio.CancelledError:
            pass

    hb = asyncio.create_task(heartbeats())

    async def finalize() -> None:
        result = await task
        hb.cancel()
        try:
            await hb
        except asyncio.CancelledError:
            pass
        await queue.put(result)
        await queue.put(None)

    finalizer = asyncio.create_task(finalize())

    try:
        while True:
            ev = await queue.get()
            if ev is None:
                break
            yield ev
    finally:
        await finalizer


def start(cfg: AppConfig, vm: VMConfig) -> AsyncIterator[Event]:
    return _stream(cfg, vm, "start", [_start], final_status="running")


def stop(cfg: AppConfig, vm: VMConfig) -> AsyncIterator[Event]:
    return _stream(cfg, vm, "stop", [_stop], final_status="stopped")


def restart(cfg: AppConfig, vm: VMConfig) -> AsyncIterator[Event]:
    return _stream(cfg, vm, "restart", [_stop, _start], final_status="running")


def reload_from_golden(cfg: AppConfig, vm: VMConfig) -> AsyncIterator[Event]:
    return _stream(
        cfg, vm, "reload",
        [_stop, _recreate_overlay, _start],
        final_status="running",
    )
