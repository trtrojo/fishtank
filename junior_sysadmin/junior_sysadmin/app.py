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

from . import projects
from .config import Config
from .index import Index

_STATIC_DIR = Path(__file__).parent / "static"


class CreateProject(BaseModel):
    name: str


def create_app(config: Config) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    index = Index.open(config.db_path)
    index.rebuild(config.workspace_root)
    app.state.config = config
    app.state.index = index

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

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    if _STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

    return app
