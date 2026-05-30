"""FastAPI app: VM listing, lifecycle actions, ad-hoc CD-ROM, config reload."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from . import lifecycle
from .builder import BuildManager
from .config import (
    AppConfig,
    GoldenSpec,
    VMConfig,
    check_golden_misconfigured,
    check_misconfigured,
    golden_path,
    list_goldens,
    list_isos,
    load_config,
    overlay_path,
    pidfile_path,
    qmp_socket_path,
    resolve_golden_version,
)
from .qemu import (
    QMP,
    build_qemu_argv,
    is_running,
    read_running_argv,
    render_command,
)


STATIC_DIR = Path(__file__).parent / "static"


class State:
    """Mutable singleton holding the live config + path that loaded it."""

    def __init__(self, cfg: AppConfig, config_path: Path):
        self.cfg = cfg
        self.config_path = config_path
        self.builder = BuildManager(cfg_getter=lambda: self.cfg)

    def reload(self) -> dict:
        old_names = {v.name for v in self.cfg.vms}
        new_cfg = load_config(self.config_path)
        new_names = {v.name for v in new_cfg.vms}
        old_map = {v.name: v for v in self.cfg.vms}
        new_map = {v.name: v for v in new_cfg.vms}

        added = sorted(new_names - old_names)
        removed = sorted(old_names - new_names)
        kept = old_names & new_names
        drifted = sorted(
            n for n in kept
            if old_map[n].model_dump() != new_map[n].model_dump()
        )
        orphans = sorted(
            n for n in removed
            if is_running(self.cfg, old_map[n])
        )

        self.cfg = new_cfg
        return {
            "added": added,
            "removed": removed,
            "drifted": drifted,
            "orphans": orphans,
        }


def _find_vm(cfg: AppConfig, name: str) -> VMConfig:
    for vm in cfg.vms:
        if vm.name == name:
            return vm
    raise HTTPException(status_code=404, detail=f"unknown vm: {name}")


_BACKING_VERSION_RE = re.compile(r"/v(\d+)\.qcow2$")


def _overlay_backed_by_version(cfg: AppConfig, vm: VMConfig) -> Optional[int]:
    """Read the overlay qcow2 header; return the version it's backed by, or None."""
    overlay = overlay_path(cfg, vm)
    if not overlay.exists():
        return None
    try:
        out = subprocess.run(
            ["qemu-img", "info", "--output=json", str(overlay)],
            capture_output=True, check=True, timeout=5,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return None
    try:
        info = json.loads(out.stdout)
    except json.JSONDecodeError:
        return None
    backing = info.get("backing-filename") or info.get("full-backing-filename")
    if not backing:
        return None
    m = _BACKING_VERSION_RE.search(backing)
    return int(m.group(1)) if m else None


def _golden_block(cfg: AppConfig, vm: VMConfig) -> dict:
    resolved = resolve_golden_version(cfg, vm.golden)
    available = list_goldens(cfg).get(vm.golden.name, [])
    overlay_v = _overlay_backed_by_version(cfg, vm)
    return {
        "name": vm.golden.name,
        "declared": vm.golden.version,           # None == "latest"
        "resolved": resolved,
        "version": resolved,                     # legacy alias for older UI
        "overlay_backed_by": overlay_v,
        "available": available,
        "newer_available": (
            overlay_v is not None and bool(available) and max(available) > overlay_v
        ) or (
            overlay_v is None and resolved is not None
            and bool(available) and max(available) > resolved
        ),
    }


def _vm_summary(cfg: AppConfig, vm: VMConfig) -> dict:
    misconf = check_misconfigured(cfg, vm)
    running = is_running(cfg, vm) if not misconf else False
    state = "misconfigured" if misconf else ("running" if running else "stopped")
    if lifecycle.lock_held(vm.name):
        state = "busy"

    drift = False
    if running:
        live = read_running_argv(cfg, vm)
        if live:
            drift = live != build_qemu_argv(cfg, vm)

    cdrom_mounted: Optional[str] = None
    if running:
        cdrom_mounted = vm.cdrom.name if vm.cdrom else None

    return {
        "name": vm.name,
        "state": state,
        "misconfigured_reasons": misconf,
        "running": running,
        "drift": drift,
        "vnc": vm.vnc.bind,
        "golden": _golden_block(cfg, vm),
        "network": vm.network.mode,
        "has_seed": vm.seed is not None,
        "cdrom_default": str(vm.cdrom) if vm.cdrom else None,
        "cdrom_mounted": cdrom_mounted,
    }


def _vm_detail(cfg: AppConfig, vm: VMConfig) -> dict:
    summary = _vm_summary(cfg, vm)
    argv = build_qemu_argv(cfg, vm)
    summary.update({
        "hardware": vm.hardware.model_dump(),
        "seed": vm.seed.model_dump(mode="json") if vm.seed else None,
        "network_detail": vm.network.model_dump(),
        "overlay_path": str(overlay_path(cfg, vm)),
        "golden_path": str(golden_path(cfg, vm.golden)),
        "qmp_socket": str(qmp_socket_path(cfg, vm)),
        "pidfile": str(pidfile_path(cfg, vm)),
        "qemu_argv": argv,
        "qemu_command": render_command(argv),
    })
    # legacy alias kept so the existing UI keeps rendering until updated:
    summary["golden_versions_available"] = summary["golden"]["available"]
    summary["newer_golden_available"] = summary["golden"]["newer_available"]
    return summary


def _golden_summary(state: "State", g: GoldenSpec) -> dict:
    cfg = state.cfg
    versions = list_goldens(cfg).get(g.name, [])
    using = [v.name for v in cfg.vms if v.golden.name == g.name]
    misconf = check_golden_misconfigured(cfg, g)
    builds = state.builder.list_builds()
    queued = [b for b in builds["queue"] if b["golden_name"] == g.name]
    running = next(
        (b for b in builds["queue"]
         if b["golden_name"] == g.name and b["phase"] not in ("queued", "done", "error", "aborted")),
        None,
    )
    return {
        "name": g.name,
        "install": {
            "iso": g.install.iso,
            "answer": g.install.answer.model_dump(mode="json"),
            "hardware": g.install.hardware.model_dump(),
            "disk_size": g.install.disk_size,
            "timeout": g.install.timeout,
            "ready": g.install.ready,
        },
        "versions": versions,
        "latest_version": max(versions) if versions else None,
        "used_by": using,
        "misconfigured_reasons": misconf,
        "queued_builds": queued,
        "running_build": running,
    }


async def _stream_response(events) -> StreamingResponse:
    async def gen():
        async for ev in events:
            yield (json.dumps(ev) + "\n").encode()

    return StreamingResponse(gen(), media_type="application/x-ndjson")


def create_app(state: State) -> FastAPI:
    app = FastAPI(title="Client Manager")

    @app.get("/api/vms")
    def list_vms():
        return [_vm_summary(state.cfg, vm) for vm in state.cfg.vms]

    @app.get("/api/vms/{name}")
    def get_vm(name: str):
        vm = _find_vm(state.cfg, name)
        return _vm_detail(state.cfg, vm)

    @app.get("/api/vms/{name}/qemu-command", response_class=JSONResponse)
    def get_qemu_command(name: str):
        vm = _find_vm(state.cfg, name)
        argv = build_qemu_argv(state.cfg, vm)
        return {"argv": argv, "rendered": render_command(argv)}

    @app.post("/api/vms/{name}/start")
    async def start(name: str):
        vm = _find_vm(state.cfg, name)
        if check_misconfigured(state.cfg, vm):
            raise HTTPException(status_code=409, detail="vm is misconfigured")
        return await _stream_response(lifecycle.start(state.cfg, vm))

    @app.post("/api/vms/{name}/stop")
    async def stop(name: str):
        vm = _find_vm(state.cfg, name)
        return await _stream_response(lifecycle.stop(state.cfg, vm))

    @app.post("/api/vms/{name}/restart")
    async def restart(name: str):
        vm = _find_vm(state.cfg, name)
        if check_misconfigured(state.cfg, vm):
            raise HTTPException(status_code=409, detail="vm is misconfigured")
        return await _stream_response(lifecycle.restart(state.cfg, vm))

    @app.post("/api/vms/{name}/reload")
    async def reload(name: str):
        vm = _find_vm(state.cfg, name)
        if check_misconfigured(state.cfg, vm):
            raise HTTPException(status_code=409, detail="vm is misconfigured")
        return await _stream_response(lifecycle.reload_from_golden(state.cfg, vm))

    class CdromMount(BaseModel):
        iso: str

    @app.get("/api/vms/{name}/cdrom")
    async def cdrom_state(name: str):
        vm = _find_vm(state.cfg, name)
        if not is_running(state.cfg, vm):
            return {"mounted": None, "running": False}
        try:
            async with QMP(qmp_socket_path(state.cfg, vm)) as q:
                blocks = await q.command("query-block")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"qmp error: {e}")
        mounted = None
        for entry in blocks:
            if entry.get("device") == "cdrom-adhoc" or entry.get("qdev") == "cd-adhoc":
                inserted = entry.get("inserted")
                if inserted:
                    mounted = Path(inserted.get("file", "")).name or None
                break
        return {"mounted": mounted, "running": True}

    @app.post("/api/vms/{name}/cdrom")
    async def cdrom_mount(name: str, body: CdromMount):
        vm = _find_vm(state.cfg, name)
        if not is_running(state.cfg, vm):
            raise HTTPException(status_code=409, detail="vm is not running")
        iso_path = (state.cfg.paths.isos / body.iso).resolve()
        try:
            iso_path.relative_to(state.cfg.paths.isos.resolve())
        except ValueError:
            raise HTTPException(status_code=400, detail="iso path escapes isos/")
        if not iso_path.exists():
            raise HTTPException(status_code=404, detail=f"iso not found: {body.iso}")
        try:
            async with QMP(qmp_socket_path(state.cfg, vm)) as q:
                await q.command("blockdev-change-medium",
                                id="cd-adhoc",
                                filename=str(iso_path),
                                format="raw")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"qmp error: {e}")
        return {"mounted": iso_path.name}

    @app.delete("/api/vms/{name}/cdrom")
    async def cdrom_eject(name: str):
        vm = _find_vm(state.cfg, name)
        if not is_running(state.cfg, vm):
            raise HTTPException(status_code=409, detail="vm is not running")
        try:
            async with QMP(qmp_socket_path(state.cfg, vm)) as q:
                await q.command("eject", id="cd-adhoc", force=True)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"qmp error: {e}")
        return {"mounted": None}

    @app.get("/api/isos")
    def isos():
        return list_isos(state.cfg)

    @app.get("/api/goldens")
    def goldens():
        # If any goldens: specs are declared, return rich per-golden info.
        # Otherwise fall back to the legacy { name: [v1, v2, ...] } shape.
        if state.cfg.goldens:
            return [_golden_summary(state, g) for g in state.cfg.goldens]
        return list_goldens(state.cfg)

    @app.post("/api/goldens/{name}/build")
    async def build_golden(name: str):
        if state.cfg.builder is None:
            raise HTTPException(status_code=400, detail="no builder configured")
        try:
            bs = await state.builder.enqueue(name)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"unknown golden: {name}")
        return bs.snapshot()

    @app.get("/api/builds")
    def list_builds():
        return state.builder.list_builds()

    @app.get("/api/builds/{build_id}")
    def get_build(build_id: str):
        bs = state.builder.get(build_id)
        if bs is None:
            raise HTTPException(status_code=404, detail="unknown build")
        return bs.snapshot()

    @app.get("/api/builds/{build_id}/stream")
    async def stream_build(build_id: str):
        bs = state.builder.get(build_id)
        if bs is None:
            raise HTTPException(status_code=404, detail="unknown build")

        async def gen():
            try:
                async for ev in state.builder.subscribe(build_id):
                    yield (json.dumps(ev) + "\n").encode()
            except KeyError:
                return

        return StreamingResponse(gen(), media_type="application/x-ndjson")

    @app.delete("/api/builds/{build_id}")
    async def cancel_build(build_id: str):
        if await state.builder.cancel(build_id):
            return {"status": "cancelled"}
        raise HTTPException(status_code=409, detail="build not in queued state")

    @app.post("/api/builds/{build_id}/abort")
    async def abort_build(build_id: str):
        if await state.builder.abort(build_id):
            return {"status": "aborting"}
        raise HTTPException(status_code=409, detail="build not running")

    @app.post("/api/reload-config")
    def reload_config():
        try:
            summary = state.reload()
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"config invalid: {e}")
        return summary

    @app.on_event("startup")
    async def _start_builder():
        await state.builder.start()

    @app.on_event("shutdown")
    async def _stop_builder():
        await state.builder.stop()

    @app.get("/")
    def root():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/app.js")
    def app_js():
        return FileResponse(STATIC_DIR / "app.js")

    @app.get("/style.css")
    def app_css():
        return FileResponse(STATIC_DIR / "style.css")

    return app
