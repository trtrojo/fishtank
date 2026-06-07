"""FastAPI app factory. Thin HTTP layer over the project service.

The index is derived state, so we rebuild it from the workspace on startup to
stay consistent with the source-of-truth lab.json files.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import goldens, projects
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


def create_app(config: Config, runtime: Runtime | None = None,
               console: ConsoleManager | None = None) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    runtime = runtime or QemuRuntime()
    console = console or ConsoleManager()
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    index = Index.open(config.db_path)
    index.rebuild(config.workspace_root)
    goldens.reconcile_all(config.workspace_root, runtime, index)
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

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    if _STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    return app
