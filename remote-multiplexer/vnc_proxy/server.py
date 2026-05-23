"""
FastAPI application — REST API, MJPEG streaming, WebSocket, and web client
for the VNC proxy.
"""

import asyncio
import json
import math
import os
import re
import secrets
import time
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Optional

import yaml
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from PIL import Image, ImageDraw, ImageFont

from .client import VNCClient


# ── Status overlay frame generator ──────────────────────────────────

_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


def _get_font(size):
    f = _font_cache.get(size)
    if f is None:
        f = ImageFont.load_default(size=size)
        _font_cache[size] = f
    return f


def _make_status_frame(width, height, tick=0, quality=60):
    img = Image.new("RGB", (width, height), (12, 12, 22))
    draw = ImageDraw.Draw(img)

    cx, cy = width // 2, height // 2
    bw, bh = min(420, width - 40), 140
    draw.rounded_rectangle(
        [cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2],
        radius=12, fill=(20, 20, 35), outline=(50, 50, 70),
    )

    dots = "." * ((tick % 3) + 1)
    heading = "Connection lost"
    sub = f"Reconnecting{dots}"

    hfont = _get_font(22)
    sfont = _get_font(16)

    hbox = draw.textbbox((0, 0), heading, font=hfont)
    sbox = draw.textbbox((0, 0), sub, font=sfont)

    draw.text((cx - (hbox[2] - hbox[0]) // 2, cy - 38),
              heading, fill=(220, 170, 50), font=hfont)
    draw.text((cx - (sbox[2] - sbox[0]) // 2, cy - 6),
              sub, fill=(160, 160, 180), font=sfont)

    n_dots = 8
    dot_r = 3
    ring_r = 14
    sy = cy + 30
    for i in range(n_dots):
        angle = 2 * math.pi * i / n_dots - (tick * 0.5)
        dx = cx + int(ring_r * math.cos(angle))
        dy = sy + int(ring_r * math.sin(angle))
        brightness = int(60 + 140 * ((i + tick) % n_dots) / n_dots)
        draw.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r],
                     fill=(brightness, brightness, brightness + 30))

    buf = BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()

# ── Models ──────────────────────────────────────────────────────────


class CreateSessionRequest(BaseModel):
    host: str
    port: int = 5900
    password: Optional[str] = None
    name: Optional[str] = None
    retry: bool = True
    retry_interval: int = 5


class SessionInfo(BaseModel):
    id: str
    name: str
    host: str
    port: int
    width: int
    height: int
    server_name: str
    status: str
    created_at: str
    predefined: bool = False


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


# ── Session ─────────────────────────────────────────────────────────


class Session:
    def __init__(self, session_id: str, name: str, host: str, port: int,
                 client: VNCClient, predefined: bool = False):
        self.id = session_id
        self.name = name
        self.host = host
        self.port = port
        self.client = client
        self.created_at = datetime.now(timezone.utc)
        self.predefined = predefined

    @property
    def connected(self):
        return self.client.connected

    def info(self) -> SessionInfo:
        # Fall back to the same defaults used by the status-overlay frame so
        # the frontend has a sane canvas size before the first real frame.
        return SessionInfo(
            id=self.id,
            name=self.name,
            host=self.host,
            port=self.port,
            width=self.client.width or 640,
            height=self.client.height or 480,
            server_name=self.client.server_name,
            status=self.client.status,
            created_at=self.created_at.isoformat(),
            predefined=self.predefined,
        )


sessions: dict[str, Session] = {}

# ── Predefined-server config ────────────────────────────────────────

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _read_yaml_config(path: str) -> dict:
    """Load and lightly-validate the proxy config YAML. Returns {} if absent."""
    try:
        with open(path) as fh:
            data = yaml.safe_load(fh) or {}
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top-level must be a mapping")
    return data


def _env_bool(name: str) -> Optional[bool]:
    """Read an env var as a boolean. Returns None if unset."""
    v = os.environ.get(name)
    if v is None:
        return None
    return v.strip().lower() in ("1", "true", "yes", "on")


def _cors_from_yaml(path: str, data: dict) -> dict:
    """Pull optional CORS knobs out of a `cors:` block."""
    block = data.get("cors")
    if block is None:
        return {}
    if not isinstance(block, dict):
        raise ValueError(f"{path}: 'cors' must be a mapping")

    allowed = {"allow_private_network"}
    out: dict = {}
    for key, value in block.items():
        if key not in allowed:
            raise ValueError(
                f"{path}: unknown cors key '{key}' "
                f"(allowed: {', '.join(sorted(allowed))})"
            )
        if value is None:
            continue
        if key == "allow_private_network":
            if not isinstance(value, bool):
                raise ValueError(f"{path}: cors.{key} must be a boolean")
            out[key] = value
    return out


def _auth_from_yaml(path: str, data: dict) -> dict:
    """Pull optional credentials out of an `auth:` block.

    Returns a dict possibly containing 'api_key', 'web_password',
    'embed_password' (only the keys actually set). Env vars take
    precedence over these at the call site.
    """
    block = data.get("auth")
    if block is None:
        return {}
    if not isinstance(block, dict):
        raise ValueError(f"{path}: 'auth' must be a mapping")

    allowed = {"api_key", "web_password", "embed_password"}
    out: dict[str, str] = {}
    for key, value in block.items():
        if key not in allowed:
            raise ValueError(
                f"{path}: unknown auth key '{key}' "
                f"(allowed: {', '.join(sorted(allowed))})"
            )
        if value is None:
            continue
        if not isinstance(value, str) or not value:
            raise ValueError(
                f"{path}: auth.{key} must be a non-empty string"
            )
        out[key] = value
    return out


def _load_predefined_servers(path: str, data: dict) -> None:
    """Create a session for each entry under `servers:`.

    Servers that are offline at startup still get a session in
    RECONNECTING state, so users see the existing interstitial and the
    proxy keeps trying to reach them in the background.
    """
    entries = data.get("servers") or []
    if not isinstance(entries, list):
        raise ValueError(f"{path}: 'servers' must be a list")

    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"{path}: servers[{i}] must be a mapping")
        sid = entry.get("id")
        host = entry.get("host")
        if not sid or not host:
            raise ValueError(
                f"{path}: servers[{i}] requires 'id' and 'host'"
            )
        if not _ID_RE.match(sid):
            raise ValueError(
                f"{path}: invalid id '{sid}' "
                "(allowed: letters, digits, '-', '_', max 64 chars)"
            )
        if sid in sessions:
            raise ValueError(f"{path}: duplicate id '{sid}'")

        port = int(entry.get("port", 5900))
        password = entry.get("password")
        name = entry.get("name") or f"{host}:{port}"
        retry_interval = int(entry.get("retry_interval", 5))

        client = VNCClient()
        client.start_with_retry(
            host, port, password,
            retry_interval=retry_interval,
        )
        sessions[sid] = Session(sid, name, host, port, client, predefined=True)


# ── Auth (api key + web/embed passwords) ────────────────────────────
#
# Three independent credentials, all optional. Each presented token is
# matched against the configured set and tagged with its label:
#
#   VNC_PROXY_API_KEY        ("api")   — direct API consumers (curl, scripts).
#   VNC_PROXY_WEB_PASSWORD   ("web")   — unlocks the web UI prompt at "/".
#   VNC_PROXY_EMBED_PASSWORD ("embed") — passed to the embed JS library
#                                        by host pages displaying sessions.
#
# Two permission tiers:
#
#   "api" / "web"   — operator: full access incl. POST/DELETE /sessions.
#   "embed"         — view tier: read + input, NOT session lifecycle.
#
# "api" and "web" are equal in permitted endpoints. The split exists so
# each surface has a rotatable secret; additionally, the web UI's prompt
# accepts ONLY the "web"-labelled token (the api key is invisible to it).

# Map of accepted token -> source label ("api" | "web" | "embed").
_VALID_CREDS: dict[str, str] = {}

# Whether to respond to CORS preflight with
# `Access-Control-Allow-Private-Network: true`. Set from
# VNC_PROXY_ALLOW_PRIVATE_NETWORK or `cors.allow_private_network` in YAML.
# Needed when a page on a less-private origin (e.g. a public site) embeds
# the viewer against a proxy on a private LAN address.
_ALLOW_PRIVATE_NETWORK: bool = False

# Paths that don't require any credential. Static web-client assets stay
# open so the page can load and prompt the user; everything else (REST,
# MJPEG video, WebSocket, /docs, /health) is gated.
_AUTH_EXEMPT_PATHS = {
    "/",
    "/sample",
    "/office",
    "/auth/info",
    "/auth/check",   # does its own credential inspection
    "/favicon.ico",
}
_AUTH_EXEMPT_PREFIXES = ("/static/",)

# Labels whose holders may create/delete sessions etc.
_OPERATOR_LABELS = frozenset({"api", "web"})


def _path_is_exempt(path: str) -> bool:
    if path in _AUTH_EXEMPT_PATHS:
        return True
    return any(path.startswith(p) for p in _AUTH_EXEMPT_PREFIXES)


def _label_for_credential(provided: Optional[str]) -> Optional[str]:
    """Return the label of a matching token, or None if no match."""
    if not provided:
        return None
    for token, label in _VALID_CREDS.items():
        if secrets.compare_digest(provided, token):
            return label
    return None


def _check_credential(provided: Optional[str]) -> bool:
    if not _VALID_CREDS:
        return True
    return _label_for_credential(provided) is not None


def _require_operator(request: Request) -> None:
    """Reject requests authenticated with a view-only credential."""
    if not _VALID_CREDS:
        return                          # auth disabled — fully privileged
    label = getattr(request.state, "cred_label", None)
    if label not in _OPERATOR_LABELS:
        raise HTTPException(
            403,
            "This action requires the web or api credential "
            "(view-tier credentials may read sessions and send input only).",
        )


# ── App ─────────────────────────────────────────────────────────────

app = FastAPI(title="VNC Proxy", version="0.2.0")


@app.middleware("http")
async def _auth_middleware(request, call_next):
    if _path_is_exempt(request.url.path):
        return await call_next(request)
    if not _VALID_CREDS:
        request.state.cred_label = None
        return await call_next(request)
    provided = (
        request.headers.get("x-api-key")
        or request.query_params.get("api_key")
    )
    label = _label_for_credential(provided)
    if label is None:
        return JSONResponse(
            {"detail": "Invalid or missing credential"},
            status_code=401,
        )
    request.state.cred_label = label
    return await call_next(request)


@app.on_event("startup")
def _startup_load_config() -> None:
    global _ALLOW_PRIVATE_NETWORK

    path = os.environ.get("VNC_PROXY_CONFIG") or "vnc_servers.yaml"
    cfg = _read_yaml_config(path)
    yaml_auth = _auth_from_yaml(path, cfg)
    yaml_cors = _cors_from_yaml(path, cfg)

    env_pna = _env_bool("VNC_PROXY_ALLOW_PRIVATE_NETWORK")
    _ALLOW_PRIVATE_NETWORK = (
        env_pna if env_pna is not None
        else yaml_cors.get("allow_private_network", False)
    )
    if _ALLOW_PRIVATE_NETWORK:
        print("CORS: Private Network Access opt-in enabled")

    # Env vars (which the CLI flags also populate) win over YAML so that
    # secrets in the environment always override anything checked in.
    api_key = (
        os.environ.get("VNC_PROXY_API_KEY")
        or yaml_auth.get("api_key")
        or None
    )
    web_pw = (
        os.environ.get("VNC_PROXY_WEB_PASSWORD")
        or yaml_auth.get("web_password")
        or None
    )
    embed_pw = (
        os.environ.get("VNC_PROXY_EMBED_PASSWORD")
        or yaml_auth.get("embed_password")
        or None
    )

    _VALID_CREDS.clear()
    if api_key:
        _VALID_CREDS[api_key] = "api"
    if web_pw:
        _VALID_CREDS[web_pw] = "web"
    if embed_pw:
        _VALID_CREDS[embed_pw] = "embed"

    if _VALID_CREDS:
        sources = sorted(set(_VALID_CREDS.values()))
        print(f"Auth enabled: {', '.join(sources)}")
    else:
        print(
            "WARNING: no credentials configured — API endpoints are "
            "unauthenticated (set VNC_PROXY_API_KEY, VNC_PROXY_WEB_PASSWORD, "
            "and/or VNC_PROXY_EMBED_PASSWORD, or define an 'auth:' block "
            "in the YAML config)"
        )

    _load_predefined_servers(path, cfg)


@app.get("/auth/info")
def auth_info():
    """Public: lets each client surface know which credential to prompt for."""
    sources = set(_VALID_CREDS.values())
    return {
        "required": bool(_VALID_CREDS),
        "api_key": "api" in sources,
        "web_password": "web" in sources,
        "embed_password": "embed" in sources,
    }


@app.get("/auth/check")
def auth_check(request: Request):
    """Public: validate a presented credential and return its label.

    Lets clients verify *which* of the three configured passwords the user
    entered, without doing a real API call. The web UI uses this to reject
    api/embed keys at its login prompt — only "web" is accepted there.
    """
    if not _VALID_CREDS:
        return {"label": None, "configured": False}
    provided = (
        request.headers.get("x-api-key")
        or request.query_params.get("api_key")
    )
    label = _label_for_credential(provided)
    if label is None:
        raise HTTPException(401, "Invalid or missing credential")
    return {"label": label, "configured": True}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Registered AFTER CORSMiddleware so it wraps OUTSIDE — it sees CORS's
# preflight response and can append the Private Network Access header
# without having to reimplement preflight handling.
@app.middleware("http")
async def _pna_middleware(request, call_next):
    response = await call_next(request)
    if (
        _ALLOW_PRIVATE_NETWORK
        and request.headers.get("access-control-request-private-network") == "true"
    ):
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


def _get_session(session_id: str) -> Session:
    s = sessions.get(session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    return s


def _require_connected(s: Session):
    if not s.connected:
        raise HTTPException(503, "Session disconnected from VNC server")


# ── Session CRUD ────────────────────────────────────────────────────


@app.post("/sessions", response_model=SessionInfo)
def create_session(req: CreateSessionRequest, request: Request):
    _require_operator(request)
    client = VNCClient()
    try:
        client.connect(
            req.host, req.port, req.password,
            retry=req.retry,
            retry_interval=req.retry_interval,
        )
    except Exception as e:
        raise HTTPException(502, f"Could not connect to VNC server: {e}")

    sid = uuid.uuid4().hex[:8]
    name = req.name or f"{req.host}:{req.port}"
    session = Session(sid, name, req.host, req.port, client)
    sessions[sid] = session
    return session.info()


@app.get("/sessions", response_model=list[SessionInfo])
def list_sessions():
    return [s.info() for s in sessions.values()]


@app.get("/sessions/{session_id}", response_model=SessionInfo)
def get_session(session_id: str):
    return _get_session(session_id).info()


@app.delete("/sessions/{session_id}")
def delete_session(session_id: str, request: Request):
    _require_operator(request)
    s = sessions.get(session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    if s.predefined:
        raise HTTPException(
            409, "Predefined sessions cannot be deleted at runtime"
        )
    sessions.pop(session_id, None)
    s.client.disconnect()
    return {"status": "disconnected"}


# ── Screenshot ──────────────────────────────────────────────────────


@app.get("/sessions/{session_id}/screenshot")
def screenshot(
    session_id: str,
    quality: int = Query(75, ge=1, le=100),
    format: str = Query("jpeg"),
):
    s = _get_session(session_id)
    _require_connected(s)

    if format == "jpeg":
        data, _ = s.client.get_jpeg(quality)
        return Response(data, media_type="image/jpeg")
    elif format == "png":
        data, _ = s.client.get_png()
        return Response(data, media_type="image/png")
    else:
        raise HTTPException(400, f"Unsupported format: {format}")


# ── Input ───────────────────────────────────────────────────────────


@app.post("/sessions/{session_id}/input/key")
def send_key(session_id: str, req: KeyInput):
    s = _get_session(session_id)
    _require_connected(s)
    s.client.send_key(req.keysym, req.down)
    return {"status": "ok"}


@app.post("/sessions/{session_id}/input/mouse")
def send_mouse(session_id: str, req: MouseInput):
    s = _get_session(session_id)
    _require_connected(s)
    s.client.send_pointer(req.x, req.y, req.buttons)
    return {"status": "ok"}


@app.post("/sessions/{session_id}/input/type")
def send_type(session_id: str, req: TypeInput):
    s = _get_session(session_id)
    _require_connected(s)
    for ch in req.text:
        keysym = ord(ch)
        s.client.send_key(keysym, down=True)
        s.client.send_key(keysym, down=False)
        time.sleep(0.01)
    return {"status": "ok", "chars": len(req.text)}


BUTTON_MAP = {"left": 1, "middle": 2, "right": 4}


@app.post("/sessions/{session_id}/input/click")
def send_click(session_id: str, req: ClickInput):
    s = _get_session(session_id)
    _require_connected(s)
    mask = BUTTON_MAP.get(req.button, 1)
    s.client.send_pointer(req.x, req.y, 0)
    s.client.send_pointer(req.x, req.y, mask)
    time.sleep(0.05)
    s.client.send_pointer(req.x, req.y, 0)
    return {"status": "ok"}


# ── MJPEG video stream ─────────────────────────────────────────────


@app.get("/sessions/{session_id}/video")
async def video_stream(
    session_id: str,
    quality: int = Query(75, ge=1, le=100),
    fps: int = Query(15, ge=1, le=60),
):
    s = _get_session(session_id)

    def _mjpeg_part(jpeg):
        return (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            b"Content-Length: " + str(len(jpeg)).encode() + b"\r\n"
            b"\r\n" + jpeg + b"\r\n"
        )

    async def generate():
        last_ver = -1
        tick = 0
        interval = 1.0 / fps
        while s.client.alive:
            if s.client.connected:
                ver = s.client.version
                if ver != last_ver:
                    jpeg, _ = s.client.get_jpeg(quality)
                    yield _mjpeg_part(jpeg)
                    last_ver = ver
                    tick = 0
            else:
                w = s.client.width or 640
                h = s.client.height or 480
                yield _mjpeg_part(_make_status_frame(w, h, tick, quality))
                tick += 1
                await asyncio.sleep(0.33)
                continue
            await asyncio.sleep(interval)

    return StreamingResponse(
        generate(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


# ── WebSocket ───────────────────────────────────────────────────────


@app.websocket("/sessions/{session_id}/ws")
async def ws_endpoint(websocket: WebSocket, session_id: str):
    # HTTP middleware doesn't run on the WS upgrade scope, so check here.
    if _VALID_CREDS:
        provided = (
            websocket.headers.get("x-api-key")
            or websocket.query_params.get("api_key")
        )
        if not _check_credential(provided):
            await websocket.close(code=4401, reason="Invalid or missing credential")
            return

    s = sessions.get(session_id)
    if not s:
        await websocket.close(code=4004, reason="Session not found")
        return

    await websocket.accept()

    async def push_frames():
        last_ver = -1
        last_status = None
        tick = 0
        try:
            while s.client.alive:
                status = s.client.status
                if status != last_status:
                    await websocket.send_text(json.dumps({
                        "type": "status",
                        "status": status,
                    }))
                    last_status = status
                    tick = 0

                if s.client.connected:
                    ver = s.client.version
                    if ver != last_ver:
                        jpeg, _ = s.client.get_jpeg(75)
                        await websocket.send_bytes(jpeg)
                        last_ver = ver
                        tick = 0
                    await asyncio.sleep(0.05)
                else:
                    w = s.client.width or 640
                    h = s.client.height or 480
                    await websocket.send_bytes(
                        _make_status_frame(w, h, tick, 60)
                    )
                    tick += 1
                    await asyncio.sleep(0.33)
        except Exception:
            pass

    frame_task = asyncio.create_task(push_frames())

    try:
        while True:
            data = await websocket.receive_json()
            t = data.get("type")
            if t == "key":
                s.client.send_key(data["keysym"], data.get("down", True))
            elif t == "mouse":
                s.client.send_pointer(
                    data["x"], data["y"], data.get("buttons", 0)
                )
    except WebSocketDisconnect:
        pass
    finally:
        frame_task.cancel()


# ── Health ──────────────────────────────────────────────────────────


@app.get("/health")
def health():
    return {
        "status": "ok",
        "sessions": len(sessions),
        "connected": sum(1 for s in sessions.values() if s.connected),
    }


# ── Web client ──────────────────────────────────────────────────────

_STATIC = os.path.join(os.path.dirname(__file__), "static")


@app.get("/")
def web_client():
    return FileResponse(
        os.path.join(_STATIC, "index.html"),
        media_type="text/html",
    )


@app.get("/office")
def office_wall():
    return FileResponse(
        os.path.join(_STATIC, "office.html"),
        media_type="text/html",
    )


@app.get("/sample")
def sample_page():
    return FileResponse(
        os.path.join(_STATIC, "sample.html"),
        media_type="text/html",
    )


app.mount("/static", StaticFiles(directory=_STATIC), name="static")
