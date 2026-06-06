"""HTTP API and static app server."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import Config, load_config
from .db import connect, initialize
from .services import (
    NotFoundError,
    ValidationError,
    create_golden_profile,
    create_project,
    list_events,
    list_golden_profiles,
    list_projects,
)


STATIC_DIR = Path(__file__).parent / "static"


class JuniorSysadminServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], config: Config):
        self.config = config
        super().__init__(server_address, RequestHandler)


class RequestHandler(BaseHTTPRequestHandler):
    server: JuniorSysadminServer

    def do_GET(self) -> None:
        try:
            self._handle_get()
        except NotFoundError as exc:
            self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except ValidationError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - final safety net
            self._json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        try:
            self._handle_post()
        except Exception as exc:  # pragma: no cover - final safety net
            self._json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def log_message(self, fmt: str, *args: object) -> None:
        # Keep test output and local logs quiet by default.
        return

    def _handle_get(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._json({"status": "ok"})
            return
        if path == "/api/projects":
            with self._conn() as conn:
                self._json({"projects": list_projects(conn)})
            return
        if path.startswith("/api/projects/") and path.endswith("/profiles"):
            project_id = self._project_id_from_path(path, suffix="/profiles")
            with self._conn() as conn:
                self._json({"profiles": list_golden_profiles(conn, project_id)})
            return
        if path == "/api/events":
            query = parse_qs(parsed.query)
            project_id = int(query["project_id"][0]) if "project_id" in query else None
            limit = int(query["limit"][0]) if "limit" in query else 100
            with self._conn() as conn:
                self._json({"events": list_events(conn, project_id=project_id, limit=limit)})
            return

        self._static(path)

    def _handle_post(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        payload = self._read_json()

        try:
            if path == "/api/projects":
                with self._conn() as conn:
                    project = create_project(
                        conn,
                        name=str(payload.get("name", "")),
                        workspace_root=self.server.config.workspace_root,
                    )
                self._json({"project": project}, HTTPStatus.CREATED)
                return
            if path.startswith("/api/projects/") and path.endswith("/profiles"):
                project_id = self._project_id_from_path(path, suffix="/profiles")
                with self._conn() as conn:
                    profile = create_golden_profile(
                        conn,
                        project_id=project_id,
                        name=str(payload.get("name", "")),
                        ram_mb=int(payload.get("ram_mb", 512)),
                        cpu_count=int(payload.get("cpu_count", 1)),
                    )
                self._json({"profile": profile}, HTTPStatus.CREATED)
                return
        except ValidationError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        except NotFoundError as exc:
            self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return

        self._json({"error": "Not found."}, HTTPStatus.NOT_FOUND)

    def _conn(self):
        conn = connect(self.server.config.db_path)
        initialize(conn)
        return conn

    def _read_json(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length") or "0")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValidationError("Request body must be valid JSON.") from exc
        if not isinstance(data, dict):
            raise ValidationError("Request body must be a JSON object.")
        return data

    def _project_id_from_path(self, path: str, *, suffix: str) -> int:
        value = path.removeprefix("/api/projects/").removesuffix(suffix).strip("/")
        if not value.isdigit():
            raise NotFoundError("Project not found.")
        return int(value)

    def _json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self, path: str) -> None:
        if path in ("", "/"):
            path = "/index.html"
        target = (STATIC_DIR / path.lstrip("/")).resolve()
        static_root = STATIC_DIR.resolve()
        if static_root not in target.parents and target != static_root:
            self._json({"error": "Not found."}, HTTPStatus.NOT_FOUND)
            return
        if not target.is_file():
            self._json({"error": "Not found."}, HTTPStatus.NOT_FOUND)
            return
        body = target.read_bytes()
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def create_server(config: Config | None = None) -> JuniorSysadminServer:
    config = config or load_config()
    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.workspace_root.mkdir(parents=True, exist_ok=True)
    with connect(config.db_path) as conn:
        initialize(conn)
    return JuniorSysadminServer((config.host, config.port), config)


def main() -> None:
    server = create_server()
    host, port = server.server_address
    print(f"Junior Sysadmin listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
