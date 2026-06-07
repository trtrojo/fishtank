"""In-browser VNC console: one upstream RFB connection per VM, fanned out to
many viewers, plus screenshot/video/input routes.

ConsoleManager owns one VNCClient per VM id (keyed, shared, lazily connected).
The upstream connects to the VM's loopback QEMU VNC port (recorded in the M1a
run file). Loopback, no auth (v1); free-for-all input.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Callable

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from . import goldens, projects, sessions
from .config import Config
from .runtime import Runtime
from .vnc.client import VNCClient


class ConsoleManager:
    def __init__(self, client_factory: Callable[[], object] = VNCClient) -> None:
        self._factory = client_factory
        self._clients: dict[str, object] = {}
        self._lock = threading.Lock()

    def get(self, vm_id: str):
        with self._lock:
            return self._clients.get(vm_id)

    def get_or_connect(self, vm_id: str, host: str, port: int):
        with self._lock:
            existing = self._clients.get(vm_id)
            if existing is not None and existing.alive:
                return existing
            if existing is not None:
                existing.disconnect()
            client = self._factory()
            client.start_with_retry(host, port)
            self._clients[vm_id] = client
            return client

    def close(self, vm_id: str) -> None:
        with self._lock:
            client = self._clients.pop(vm_id, None)
        if client is not None:
            client.disconnect()

    def close_all(self) -> None:
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for c in clients:
            c.disconnect()


BUTTON_MAP = {"left": 1, "middle": 2, "right": 4}


def type_string(client, text: str, delay: float = 0.01) -> None:
    """Send a string as a sequence of key press/release events (keysym=ord)."""
    for ch in text:
        keysym = ord(ch)
        client.send_key(keysym, True)
        client.send_key(keysym, False)
        if delay:
            time.sleep(delay)


def send_click(client, x: int, y: int, button: str = "left",
               delay: float = 0.05) -> None:
    """Move to (x,y), press the button, then release."""
    mask = BUTTON_MAP.get(button, 1)
    client.send_pointer(x, y, 0)
    client.send_pointer(x, y, mask)
    if delay:
        time.sleep(delay)
    client.send_pointer(x, y, 0)


class KeyInput(BaseModel):
    keysym: int
    down: bool = True


class MouseInput(BaseModel):
    x: int
    y: int
    buttons: int = 0


class TypeInput(BaseModel):
    text: str


class ClickInput(BaseModel):
    x: int
    y: int
    button: str = "left"


def _resolve_client(config: Config, runtime: Runtime, console: "ConsoleManager",
                    slug: str, gid: str):
    """Return the shared upstream VNC client for a running builder, or raise."""
    try:
        projects.get_project(config.workspace_root, slug)
    except projects.ProjectNotFoundError:
        raise HTTPException(status_code=404, detail="project not found")
    root = config.workspace_root / "projects" / slug
    if not sessions.is_running(root, gid, runtime):
        console.close(gid)
        raise HTTPException(status_code=409, detail="builder is not running")
    session = sessions.read_session(root, gid)
    if session is None:
        console.close(gid)
        raise HTTPException(status_code=409, detail="builder is not running")
    return console.get_or_connect(gid, "127.0.0.1", session["vnc_port"])


def _golden_name(config: Config, runtime: Runtime, slug: str, vm_id: str) -> str:
    return goldens.golden_status(config.workspace_root, slug, vm_id, runtime)["name"]


def _slot_name(config: Config, runtime: Runtime, slug: str, vm_id: str) -> str:
    from . import slots
    return slots.slot_status(config.workspace_root, slug, vm_id, runtime)["name"]


def _mvm_name(config: Config, runtime: Runtime, slug: str, vm_id: str) -> str:
    from . import management
    return management.mvm_status(config.workspace_root, slug, vm_id, runtime)["name"]


def make_console_router(config: Config, runtime: Runtime,
                        console: "ConsoleManager") -> APIRouter:
    router = APIRouter()

    def _register(kind: str, name_fn) -> None:
        base = "/api/projects/{slug}/" + kind + "/{vm_id}/console"

        @router.get(base)
        def console_meta(slug: str, vm_id: str) -> dict:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            return {"id": vm_id, "name": name_fn(config, runtime, slug, vm_id),
                    "width": client.width or 1024, "height": client.height or 768,
                    "status": client.status}

        @router.get(base + "/screenshot")
        def console_screenshot(slug: str, vm_id: str,
                               quality: int = Query(75, ge=1, le=100),
                               format: str = Query("jpeg")) -> Response:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            if format == "png":
                data, _ = client.get_png()
                return Response(data, media_type="image/png")
            data, _ = client.get_jpeg(quality)
            return Response(data, media_type="image/jpeg")

        @router.get(base + "/video")
        def console_video(slug: str, vm_id: str,
                          quality: int = Query(75, ge=1, le=100),
                          fps: int = Query(15, ge=1, le=60)) -> StreamingResponse:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            root = config.workspace_root / "projects" / slug

            def gen():
                last = -1
                ticks = 0
                interval = 1.0 / fps
                while client.alive:
                    ticks += 1
                    if ticks % max(1, fps) == 0 and not sessions.is_running(root, vm_id, runtime):
                        console.close(vm_id)
                        break
                    if client.connected and client.version != last:
                        jpeg, _ = client.get_jpeg(quality)
                        last = client.version
                        yield (b"--frame\r\nContent-Type: image/jpeg\r\n"
                               b"Content-Length: " + str(len(jpeg)).encode()
                               + b"\r\n\r\n" + jpeg + b"\r\n")
                    time.sleep(interval)

            return StreamingResponse(
                gen(), media_type="multipart/x-mixed-replace; boundary=frame")

        @router.post(base + "/input/key")
        def console_key(slug: str, vm_id: str, body: KeyInput) -> dict:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            client.send_key(body.keysym, body.down)
            return {"status": "ok"}

        @router.post(base + "/input/mouse")
        def console_mouse(slug: str, vm_id: str, body: MouseInput) -> dict:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            client.send_pointer(body.x, body.y, body.buttons)
            return {"status": "ok"}

        @router.post(base + "/input/type")
        def console_type(slug: str, vm_id: str, body: TypeInput) -> dict:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            type_string(client, body.text)
            return {"status": "ok", "chars": len(body.text)}

        @router.post(base + "/input/click")
        def console_click(slug: str, vm_id: str, body: ClickInput) -> dict:
            client = _resolve_client(config, runtime, console, slug, vm_id)
            send_click(client, body.x, body.y, body.button)
            return {"status": "ok"}

        @router.websocket(base + "/ws")
        async def console_ws(websocket: WebSocket, slug: str, vm_id: str):
            root = config.workspace_root / "projects" / slug
            if not sessions.is_running(root, vm_id, runtime):
                await websocket.close(code=4409, reason="vm not running")
                return
            session = sessions.read_session(root, vm_id)
            if session is None:
                await websocket.close(code=4409, reason="vm not running")
                return
            client = console.get_or_connect(vm_id, "127.0.0.1", session["vnc_port"])
            await websocket.accept()

            async def push():
                last_ver, last_status = -1, None
                ticks = 0
                try:
                    while client.alive:
                        ticks += 1
                        if ticks % 20 == 0 and not sessions.is_running(root, vm_id, runtime):
                            console.close(vm_id)
                            break
                        if client.status != last_status:
                            await websocket.send_text(
                                json.dumps({"type": "status", "status": client.status}))
                            last_status = client.status
                        if client.connected and client.version != last_ver:
                            jpeg, _ = client.get_jpeg(75)
                            await websocket.send_bytes(jpeg)
                            last_ver = client.version
                        await asyncio.sleep(0.05)
                except Exception:
                    pass

            task = asyncio.create_task(push())
            try:
                while True:
                    data = await websocket.receive_json()
                    t = data.get("type")
                    if t == "key":
                        client.send_key(data["keysym"], data.get("down", True))
                    elif t == "mouse":
                        client.send_pointer(data["x"], data["y"], data.get("buttons", 0))
            except WebSocketDisconnect:
                pass
            finally:
                task.cancel()

    _register("goldens", _golden_name)
    _register("slots", _slot_name)
    _register("managements", _mvm_name)
    return router
