"""FastAPI app factory. Thin HTTP layer over the project service.

The index is derived state, so we rebuild it from the workspace on startup to
stay consistent with the source-of-truth lab.json files.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import goldens, management, media, power, projects, slots
from .config import Config
from .console import ConsoleManager, make_console_router
from .index import Index
from .manifest import read_lab
from .runtime import QemuRuntime, Runtime

_STATIC_DIR = Path(__file__).parent / "static"


class CreateProject(BaseModel):
    name: str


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


class CreateSlot(BaseModel):
    name: str
    hostname: str
    golden_id: str
    role: str | None = None


class EditSlot(BaseModel):
    hostname: str | None = None
    role: str | None = None
    launch_config: dict | None = None
    answer_media: dict | None = None


class StopSlot(BaseModel):
    force: bool = False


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


class StopMvm(BaseModel):
    force: bool = False


class CreateSnapshot(BaseModel):
    label: str
    description: str = ""


class ProtectSnapshot(BaseModel):
    protected: bool


class PowerRequest(BaseModel):
    action: str
    vms: list[dict]          # [{"id": str, "kind": "golden"|"slot"}]


class SetCd(BaseModel):
    kind: str
    id: str
    iso: str | None = None


def create_app(config: Config, runtime: Runtime | None = None,
               console: ConsoleManager | None = None) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    runtime = runtime or QemuRuntime()
    console = console or ConsoleManager()
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    index = Index.open(config.db_path)
    index.rebuild(config.workspace_root)
    goldens.reconcile_all(config.workspace_root, runtime, index)
    slots.reconcile_all(config.workspace_root, runtime)
    management.reconcile_all(config.workspace_root, runtime)
    app.state.config = config
    app.state.index = index
    app.state.runtime = runtime
    app.state.console = console
    app.include_router(make_console_router(config, runtime, console))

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
        # NOTE (M0): the existence check and the events read are not atomic; a
        # concurrent delete could yield [] instead of 404. Benign for the
        # loopback single-operator tool; revisit when M1 adds concurrency.
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        return index.list_events(slug)

    @app.get("/api/projects/{slug}/goldens")
    def list_goldens(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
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
        except goldens.GoldenExistsError:
            raise HTTPException(status_code=409, detail="golden name already exists")
        except goldens.GoldenError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return g.to_dict()

    @app.get("/api/projects/{slug}/goldens/{gid}")
    def get_golden(slug: str, gid: str) -> dict:
        try:
            return goldens.golden_status(config.workspace_root, slug, gid, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")

    @app.post("/api/projects/{slug}/goldens/{gid}/start")
    def start_builder(slug: str, gid: str) -> dict:
        try:
            return goldens.start_builder(config.workspace_root, slug, gid,
                                         index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    @app.post("/api/projects/{slug}/goldens/{gid}/stop")
    def stop_builder(slug: str, gid: str, body: StopBuilder) -> dict:
        try:
            goldens.stop_builder(config.workspace_root, slug, gid, index,
                                 runtime, force=body.force)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        console.close(gid)
        return {"stopped": True}

    @app.post("/api/projects/{slug}/goldens/{gid}/finalize")
    def finalize_golden(slug: str, gid: str, body: FinalizeGolden) -> dict:
        try:
            g = goldens.finalize(config.workspace_root, slug, gid, index,
                                 runtime, confirm_generalized=body.confirm_generalized)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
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
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenExistsError:
            raise HTTPException(status_code=409, detail="golden name already exists")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return g.to_dict()

    @app.delete("/api/projects/{slug}/goldens/{gid}", status_code=204)
    def delete_golden(slug: str, gid: str) -> None:
        try:
            goldens.delete_golden(config.workspace_root, slug, gid, index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except goldens.GoldenNotFoundError:
            raise HTTPException(status_code=404, detail="golden not found")
        except goldens.GoldenStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        console.close(gid)

    @app.get("/api/projects/{slug}/slots")
    def list_slots(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        lab = read_lab(config.workspace_root / "projects" / slug)
        return [slots.slot_status(config.workspace_root, slug, d["id"], runtime)
                for d in lab.slots]

    @app.post("/api/projects/{slug}/slots", status_code=201)
    def create_slot(slug: str, body: CreateSlot) -> dict:
        try:
            s = slots.create_slot(config.workspace_root, slug, body.name,
                                  body.golden_id, index, hostname=body.hostname,
                                  role=body.role)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except slots.SlotExistsError:
            raise HTTPException(status_code=409, detail="slot name already exists")
        except slots.SlotError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return s.to_dict()

    @app.get("/api/projects/{slug}/slots/{sid}")
    def get_slot(slug: str, sid: str) -> dict:
        try:
            return slots.slot_status(config.workspace_root, slug, sid, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except slots.SlotNotFoundError:
            raise HTTPException(status_code=404, detail="slot not found")

    @app.patch("/api/projects/{slug}/slots/{sid}")
    def edit_slot(slug: str, sid: str, body: EditSlot) -> dict:
        try:
            s = slots.edit_slot(config.workspace_root, slug, sid, index,
                                hostname=body.hostname, role=body.role,
                                launch_config=body.launch_config,
                                answer_media=body.answer_media)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except slots.SlotNotFoundError:
            raise HTTPException(status_code=404, detail="slot not found")
        return s.to_dict()

    @app.delete("/api/projects/{slug}/slots/{sid}", status_code=204)
    def delete_slot(slug: str, sid: str) -> None:
        try:
            slots.delete_slot(config.workspace_root, slug, sid, index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except slots.SlotNotFoundError:
            raise HTTPException(status_code=404, detail="slot not found")
        except slots.SlotStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        console.close(sid)

    def _slot_action(action, slug, sid, **kw):
        try:
            return action(config.workspace_root, slug, sid, index, runtime, **kw)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except slots.SlotNotFoundError:
            raise HTTPException(status_code=404, detail="slot not found")
        except slots.SlotStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except slots.SlotError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/projects/{slug}/slots/{sid}/deploy")
    def deploy_slot(slug: str, sid: str) -> dict:
        return _slot_action(slots.deploy_slot, slug, sid).to_dict()

    @app.post("/api/projects/{slug}/slots/{sid}/undeploy")
    def undeploy_slot(slug: str, sid: str) -> dict:
        return _slot_action(slots.undeploy_slot, slug, sid).to_dict()

    @app.post("/api/projects/{slug}/slots/{sid}/start")
    def start_slot(slug: str, sid: str) -> dict:
        return _slot_action(slots.start_slot, slug, sid)

    @app.post("/api/projects/{slug}/slots/{sid}/stop")
    def stop_slot(slug: str, sid: str, body: StopSlot) -> dict:
        _slot_action(slots.stop_slot, slug, sid, force=body.force)
        console.close(sid)
        return {"stopped": True}

    @app.post("/api/projects/{slug}/slots/{sid}/reset")
    def reset_slot(slug: str, sid: str) -> dict:
        return _slot_action(slots.reset_slot, slug, sid).to_dict()

    @app.get("/api/projects/{slug}/vms")
    def list_vms(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        lab = read_lab(config.workspace_root / "projects" / slug)
        vms: list[dict] = []
        for d in lab.goldens:
            if not d.get("builder"):          # ready goldens are sealed, not VMs; draft goldens (with a builder) appear here
                continue
            st = goldens.golden_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "golden", "id": d["id"], "name": st["name"],
                        "state": st["state"], "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port"),
                        "cd": (d.get("builder") or {}).get("install_iso")})
        for d in lab.slots:
            st = slots.slot_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "slot", "id": d["id"], "name": st["name"],
                        "state": st["state"], "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port"),
                        "cd": d.get("launch_config", {}).get("cd")})
        for d in lab.management_vms:
            st = management.mvm_status(config.workspace_root, slug, d["id"], runtime)
            vms.append({"kind": "management", "id": d["id"], "name": st["name"],
                        "state": "running" if st["running"] else "stopped",
                        "running": st["running"],
                        "vnc_port": (st["session"] or {}).get("vnc_port"),
                        "cd": d.get("cd")})
        return vms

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
                    elif kind == "management":
                        management.start_mvm(config.workspace_root, slug, vid,
                                             index, runtime)
                    else:
                        raise ValueError(f"cannot start kind {kind!r}")
                else:
                    try:
                        power.power_action(root, vid, runtime, body.action)
                    finally:
                        if body.action == "off":
                            console.close(vid)
                results.append({"id": vid, "ok": True})
            except Exception as exc:
                results.append({"id": vid, "ok": False, "error": str(exc)})
        return {"results": results}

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

    @app.get("/api/projects/{slug}/managements")
    def list_mvms(slug: str) -> list[dict]:
        try:
            projects.get_project(config.workspace_root, slug)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        lab = read_lab(config.workspace_root / "projects" / slug)
        return [management.mvm_status(config.workspace_root, slug, d["id"], runtime)
                for d in lab.management_vms]

    @app.post("/api/projects/{slug}/managements", status_code=201)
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

    @app.get("/api/projects/{slug}/managements/{mid}")
    def get_mvm(slug: str, mid: str) -> dict:
        try:
            return management.mvm_status(config.workspace_root, slug, mid, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")

    @app.patch("/api/projects/{slug}/managements/{mid}")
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

    @app.delete("/api/projects/{slug}/managements/{mid}", status_code=204)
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

    @app.post("/api/projects/{slug}/managements/{mid}/start")
    def start_mvm(slug: str, mid: str) -> dict:
        try:
            return management.start_mvm(config.workspace_root, slug, mid, index, runtime)
        except projects.ProjectNotFoundError:
            raise HTTPException(status_code=404, detail="project not found")
        except management.MgmtNotFoundError:
            raise HTTPException(status_code=404, detail="management VM not found")

    @app.post("/api/projects/{slug}/managements/{mid}/stop")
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

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    if _STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    return app
