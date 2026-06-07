# M1b — In-Browser VNC Console (vendored multiplexer) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give each running VM an in-browser console by vendoring the `remote-multiplexer` VNC stack: one shared upstream RFB connection per VM fanned out as JPEG-over-WebSocket to N browser viewers, plus a per-VM screenshot / MJPEG-video / input-injection API. In M1b the only running VMs are golden builders, so the console attaches to the builder; the design is VM-id-keyed so slots/management VMs get it for free later.

**Architecture:** A vendored, pure-Python `VNCClient` (RFB 3.8, framebuffer → JPEG) connects once to a VM's loopback QEMU VNC port (the `vnc_port` already recorded in the run file by M1a's `sessions`). A `ConsoleManager` owns one `VNCClient` per VM id and hands the *same* client to every viewer (the fan-out). A console `APIRouter` exposes a WebSocket (pushes JPEG frames + status, receives key/mouse) and HTTP routes (meta, screenshot, MJPEG video, input key/mouse/type/click). The vendored `VNCViewer` browser component renders frames to a `<canvas>` and proxies input. Everything is loopback, no auth (v1). The `Runtime` and `ConsoleManager` are injected into the app so tests use fakes.

**Tech Stack:** Python 3.12; new deps **Pillow** (framebuffer→JPEG, required by the vendored client) and **websockets** (uvicorn's WS backend for real serving — FastAPI `TestClient` WS works without it). Vendored from `/home/trojo/fishtank/remote-multiplexer/vnc_proxy/` (`client.py`, `static/vnc-viewer.js`). Builds on M1a (`sessions` run files + `vnc_port`, `goldens`, `runtime`, `app`).

---

## Spec references

Implements the deferred console half of **M1** (`PLAN.md` *Console and Display*):

> Console access reuses the remote-multiplexer pattern: a built-in VNC multiplexer serves the browser, fanning out one upstream connection per VM to many viewers… Frames are sent as JPEG over WebSocket… N viewers per VM… plus a per-VM screenshot/video/input API; free-for-all input.

Out of scope (later milestones): the multi-VM **grid/wall dashboard** and **bulk power** (M3 *Lab Control Panel*); slots/management-VM consoles light up automatically once those VMs exist (M2/M4) because the console is VM-id-keyed.

### Design decisions baked into this plan

- **Vendor, don't rewrite.** `VNCClient` is copied **verbatim** from `remote-multiplexer/vnc_proxy/client.py` into `junior_sysadmin/vnc/client.py` (it is self-contained, depends only on Pillow). The server's auth/YAML/CORS/predefined-server machinery is **dropped** — junior_sysadmin is loopback, no-auth, with dynamic VM-id-keyed sessions.
- **Sessions keyed by VM id, created lazily, shared.** The console connects to `127.0.0.1:<vnc_port>` (from the M1a run file) the first time any viewer asks, and reuses that one upstream `VNCClient` for all viewers (the fan-out). `start_with_retry` makes it resilient to a brief boot race.
- **Free-for-all input** (last-writer-wins) — fits v1's trusted local single operator (matches `PLAN.md`).
- **Teardown is explicit + lazy.** Stopping/deleting a builder closes its console session (app routes call `console.close(vm_id)`); `get_or_connect` also prunes a dead client and refuses when the VM isn't running.
- **Injectable for tests.** `create_app(config, runtime=None, console=None)`. Unit tests inject a `ConsoleManager` whose client factory yields a `FakeVNCClient`, so every route (incl. WebSocket via `TestClient.websocket_connect`) is testable without QEMU. One gated test exercises a **real** `VNCClient` against a **real** QEMU VNC port end-to-end.

## File Structure (M1b)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/vnc/__init__.py` | package marker |
| `junior_sysadmin/vnc/client.py` | **vendored verbatim** RFB 3.8 `VNCClient` |
| `junior_sysadmin/console.py` | `ConsoleManager` (one client per VM, fan-out, teardown), input helpers (`send_type`, `send_click`), and `make_console_router(config, runtime, console)` (WS + HTTP routes) |
| `junior_sysadmin/app.py` | (modify) inject `ConsoleManager`, include the console router, close consoles on stop/delete |
| `junior_sysadmin/static/vnc-viewer.js` | **vendored + adapted** `VNCViewer` (configurable `basePath`) |
| `junior_sysadmin/static/index.html` / `app.js` / `style.css` | (modify) a "Console" button on a running golden opens the viewer |
| `tests/fakes.py` | (modify) add `FakeVNCClient` |
| `tests/test_*.py` | console manager / routes / WS unit tests + a gated real-QEMU console test |

---

## Task 1: Vendor the VNC client + add deps

Copy the pure-Python RFB client in unchanged and add the two runtime dependencies.

**Files:**
- Create: `junior_sysadmin/vnc/__init__.py`, `junior_sysadmin/vnc/client.py`
- Modify: `pyproject.toml`
- Test: `tests/test_vnc_client_vendored.py`

- [ ] **Step 1: Add deps (USER/CONTROLLER ACTION)**

Add `pillow` and `websockets` to `pyproject.toml` `[project].dependencies`:

```toml
dependencies = [
    "fastapi>=0.110",
    "uvicorn>=0.29",
    "pillow>=10.0",
    "websockets>=12.0",
]
```

Then install into the project venv (controller-run, contained, no sudo):

Run: `.venv/bin/pip install "pillow>=10.0" "websockets>=12.0"`
Verify: `.venv/bin/python -c "import PIL, websockets; print('ok')"` → `ok`

- [ ] **Step 2: Vendor the client verbatim**

```bash
mkdir -p junior_sysadmin/vnc
: > junior_sysadmin/vnc/__init__.py
cp /home/trojo/fishtank/remote-multiplexer/vnc_proxy/client.py junior_sysadmin/vnc/client.py
```

Do **not** edit `client.py` — it is vendored as-is (RFB 3.8, framebuffer, `get_jpeg`/`get_png`/`send_key`/`send_pointer`/`connect`/`start_with_retry`/`disconnect`, status `connected`/`reconnecting`/`disconnected`).

- [ ] **Step 3: Write the failing test**

```python
# tests/test_vnc_client_vendored.py
from junior_sysadmin.vnc.client import (
    STATUS_DISCONNECTED,
    VNCClient,
)


def test_client_constructs_disconnected():
    c = VNCClient()
    assert c.status == STATUS_DISCONNECTED
    assert c.connected is False
    assert c.alive is False


def test_input_is_noop_when_disconnected():
    c = VNCClient()
    # Must not raise when not connected (guards on self.connected).
    c.send_key(0xFF0D, True)
    c.send_pointer(10, 10, 1)


def test_des_encrypt_is_deterministic_16_bytes():
    # The vendored VNC-DES helper must survive the copy intact.
    from junior_sysadmin.vnc.client import _vnc_des_encrypt
    out = _vnc_des_encrypt("secret", b"\x00" * 16)
    assert isinstance(out, bytes) and len(out) == 16
    assert _vnc_des_encrypt("secret", b"\x00" * 16) == out
```

- [ ] **Step 4: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_vnc_client_vendored.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.vnc'` (before the copy) — if you ran the copy first it should already pass; in that case do the copy in this step and re-run.

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_vnc_client_vendored.py -v`
Expected: PASS (3 passed)

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/vnc/__init__.py junior_sysadmin/vnc/client.py pyproject.toml tests/test_vnc_client_vendored.py
git commit -m "feat: vendor pure-Python RFB VNCClient + add pillow/websockets deps

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: FakeVNCClient + ConsoleManager

The fan-out core: one `VNCClient` per VM id, shared across viewers, lazily connected, prunable. Injectable client factory so tests never touch real sockets.

**Files:**
- Modify: `tests/fakes.py` (add `FakeVNCClient`)
- Create: `junior_sysadmin/console.py`
- Test: `tests/test_console_manager.py`

- [ ] **Step 1: Add `FakeVNCClient` to `tests/fakes.py`**

Append:

```python
class FakeVNCClient:
    """In-memory stand-in for vnc.client.VNCClient for console tests."""

    def __init__(self) -> None:
        self.host = None
        self.port = None
        self.width = 1024
        self.height = 768
        self.server_name = "fake"
        self.version = 0
        self._connected = False
        self.status = "disconnected"
        self.keys: list[tuple[int, bool]] = []
        self.pointers: list[tuple[int, int, int]] = []
        self.disconnected = False

    # connection
    def start_with_retry(self, host, port, password=None, **kw) -> None:
        self.host, self.port = host, port
        self._connected = True
        self.status = "connected"

    def connect(self, host, port=5900, password=None, **kw) -> None:
        self.start_with_retry(host, port, password)

    def disconnect(self) -> None:
        self._connected = False
        self.disconnected = True
        self.status = "disconnected"

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def alive(self) -> bool:
        return self._connected

    # frames
    def bump(self) -> None:
        self.version += 1

    def get_jpeg(self, quality=75):
        return b"\xff\xd8fakejpeg\xff\xd9", self.version

    def get_png(self):
        return b"\x89PNGfake", self.version

    # input
    def send_key(self, keysym, down=True) -> None:
        self.keys.append((keysym, down))

    def send_pointer(self, x, y, buttons=0) -> None:
        self.pointers.append((x, y, buttons))
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_console_manager.py
from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeVNCClient


def _mgr():
    return ConsoleManager(client_factory=FakeVNCClient)


def test_get_or_connect_creates_and_connects():
    m = _mgr()
    c = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert isinstance(c, FakeVNCClient)
    assert (c.host, c.port) == ("127.0.0.1", 5901)
    assert c.connected is True


def test_get_or_connect_reuses_same_client():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert a is b  # fan-out: one upstream shared


def test_get_or_connect_replaces_dead_client():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    a.disconnect()  # upstream died
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert b is not a
    assert b.connected is True


def test_close_disconnects_and_forgets():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    m.close("gld_01")
    assert a.disconnected is True
    b = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    assert b is not a


def test_close_unknown_is_noop():
    m = _mgr()
    m.close("nope")  # must not raise


def test_close_all():
    m = _mgr()
    a = m.get_or_connect("gld_01", "127.0.0.1", 5901)
    b = m.get_or_connect("gld_02", "127.0.0.1", 5902)
    m.close_all()
    assert a.disconnected and b.disconnected
    assert m.get("gld_01") is None


def test_get_returns_none_when_absent():
    assert _mgr().get("gld_01") is None
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_console_manager.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.console'`

- [ ] **Step 4: Write minimal implementation**

```python
# junior_sysadmin/console.py
"""In-browser VNC console: one upstream RFB connection per VM, fanned out to
many viewers, plus screenshot/video/input routes.

ConsoleManager owns one VNCClient per VM id (keyed, shared, lazily connected).
The upstream connects to the VM's loopback QEMU VNC port (recorded in the M1a
run file). Loopback, no auth (v1); free-for-all input.
"""

from __future__ import annotations

import threading
from typing import Callable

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
```

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_console_manager.py -v`
Expected: PASS (7 passed)

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/console.py tests/fakes.py tests/test_console_manager.py
git commit -m "feat: ConsoleManager (one upstream VNC client per VM, fanned out) + FakeVNCClient

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: Console input helpers (type / click)

Pure helpers that turn a string into key events and a click into a press/release pair — kept out of the route handlers so they're unit-testable.

**Files:**
- Modify: `junior_sysadmin/console.py`
- Test: `tests/test_console_input.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_console_input.py
from junior_sysadmin.console import BUTTON_MAP, send_click, type_string
from tests.fakes import FakeVNCClient


def test_type_string_presses_and_releases_each_char():
    c = FakeVNCClient()
    type_string(c, "Hi", delay=0)
    # each char: down then up, keysym == ord(char)
    assert c.keys == [
        (ord("H"), True), (ord("H"), False),
        (ord("i"), True), (ord("i"), False),
    ]


def test_send_click_left_press_release():
    c = FakeVNCClient()
    send_click(c, 30, 40, "left", delay=0)
    # move-to (buttons 0), press (mask), release (0)
    assert c.pointers == [(30, 40, 0), (30, 40, 1), (30, 40, 0)]


def test_send_click_right_uses_button_mask():
    c = FakeVNCClient()
    send_click(c, 5, 6, "right", delay=0)
    assert c.pointers[1] == (5, 6, BUTTON_MAP["right"])


def test_send_click_unknown_button_defaults_left():
    c = FakeVNCClient()
    send_click(c, 1, 2, "bogus", delay=0)
    assert c.pointers[1] == (1, 2, 1)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_console_input.py -v`
Expected: FAIL — `ImportError: cannot import name 'BUTTON_MAP'`

- [ ] **Step 3: Write minimal implementation (append to `junior_sysadmin/console.py`)**

Add `import time` to the top imports (next to `import threading`), then append:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_console_input.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/console.py tests/test_console_input.py
git commit -m "feat: console input helpers (type_string, send_click)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: Console HTTP routes (meta / screenshot / video / input)

A console `APIRouter` under the golden path, resolving the upstream client via the manager (requires the builder running) and serving capture + input. WebSocket comes in Task 5.

**Files:**
- Modify: `junior_sysadmin/console.py` (add `make_console_router`), `junior_sysadmin/app.py` (inject + include)
- Test: `tests/test_console_routes.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_console_routes.py
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeRuntime, FakeVNCClient


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    console = ConsoleManager(client_factory=FakeVNCClient)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, console, gid


def _start(client, gid):
    return client.post(f"/api/projects/corp-lab/goldens/{gid}/start").json()


def test_meta_requires_running_builder(ctx):
    client, rt, console, gid = ctx
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert r.status_code == 409  # not started


def test_meta_when_running(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == gid
    assert body["name"] == "WinXP"
    assert body["width"] == 1024 and body["height"] == 768
    # connecting created exactly one shared upstream client
    assert console.get(gid) is not None


def test_screenshot_returns_jpeg(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console/screenshot")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content.startswith(b"\xff\xd8")


def test_screenshot_png(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console/screenshot?format=png")
    assert r.headers["content-type"] == "image/png"


def test_input_key_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/key",
                    json={"keysym": 0xFF0D, "down": True})
    assert r.status_code == 200
    assert console.get(gid).keys == [(0xFF0D, True)]


def test_input_type_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/type",
                json={"text": "ab"})
    assert console.get(gid).keys == [
        (ord("a"), True), (ord("a"), False),
        (ord("b"), True), (ord("b"), False),
    ]


def test_input_click_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/click",
                json={"x": 7, "y": 8, "button": "left"})
    assert console.get(gid).pointers[-1] == (7, 8, 0)


def test_console_missing_project_404(ctx):
    client, rt, console, gid = ctx
    r = client.get("/api/projects/nope/goldens/gld_x/console")
    assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_console_routes.py -v`
Expected: FAIL — `TypeError: create_app() got an unexpected keyword argument 'console'`

- [ ] **Step 3: Append `make_console_router` to `junior_sysadmin/console.py`**

Add these imports at the top of `console.py`:

```python
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from . import goldens, projects, sessions
from .config import Config
from .runtime import Runtime
```

Then append:

```python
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
    return console.get_or_connect(gid, "127.0.0.1", session["vnc_port"])


def make_console_router(config: Config, runtime: Runtime,
                        console: "ConsoleManager") -> APIRouter:
    router = APIRouter()
    base = "/api/projects/{slug}/goldens/{gid}/console"

    @router.get(base)
    def console_meta(slug: str, gid: str) -> dict:
        client = _resolve_client(config, runtime, console, slug, gid)
        st = goldens.golden_status(config.workspace_root, slug, gid, runtime)
        return {"id": gid, "name": st["name"],
                "width": client.width or 1024, "height": client.height or 768,
                "status": client.status}

    @router.get(base + "/screenshot")
    def console_screenshot(slug: str, gid: str,
                           quality: int = Query(75, ge=1, le=100),
                           format: str = Query("jpeg")) -> Response:
        client = _resolve_client(config, runtime, console, slug, gid)
        if format == "png":
            data, _ = client.get_png()
            return Response(data, media_type="image/png")
        data, _ = client.get_jpeg(quality)
        return Response(data, media_type="image/jpeg")

    @router.get(base + "/video")
    def console_video(slug: str, gid: str,
                      quality: int = Query(75, ge=1, le=100),
                      fps: int = Query(15, ge=1, le=60)) -> StreamingResponse:
        import time as _time
        client = _resolve_client(config, runtime, console, slug, gid)

        def gen():
            last = -1
            interval = 1.0 / fps
            while client.alive:
                if client.connected and client.version != last:
                    jpeg, _ = client.get_jpeg(quality)
                    last = client.version
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\n"
                           b"Content-Length: " + str(len(jpeg)).encode()
                           + b"\r\n\r\n" + jpeg + b"\r\n")
                _time.sleep(interval)

        return StreamingResponse(
            gen(), media_type="multipart/x-mixed-replace; boundary=frame")

    @router.post(base + "/input/key")
    def console_key(slug: str, gid: str, body: KeyInput) -> dict:
        client = _resolve_client(config, runtime, console, slug, gid)
        client.send_key(body.keysym, body.down)
        return {"status": "ok"}

    @router.post(base + "/input/mouse")
    def console_mouse(slug: str, gid: str, body: MouseInput) -> dict:
        client = _resolve_client(config, runtime, console, slug, gid)
        client.send_pointer(body.x, body.y, body.buttons)
        return {"status": "ok"}

    @router.post(base + "/input/type")
    def console_type(slug: str, gid: str, body: TypeInput) -> dict:
        client = _resolve_client(config, runtime, console, slug, gid)
        type_string(client, body.text)
        return {"status": "ok", "chars": len(body.text)}

    @router.post(base + "/input/click")
    def console_click(slug: str, gid: str, body: ClickInput) -> dict:
        client = _resolve_client(config, runtime, console, slug, gid)
        send_click(client, body.x, body.y, body.button)
        return {"status": "ok"}

    return router
```

- [ ] **Step 4: Wire it into `junior_sysadmin/app.py`**

Add to the imports near the top:

```python
from .console import ConsoleManager, make_console_router
```

Change the factory signature and startup. Replace:

```python
def create_app(config: Config, runtime: Runtime | None = None) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    runtime = runtime or QemuRuntime()
```

with:

```python
def create_app(config: Config, runtime: Runtime | None = None,
               console: ConsoleManager | None = None) -> FastAPI:
    app = FastAPI(title="Junior Sysadmin")
    runtime = runtime or QemuRuntime()
    console = console or ConsoleManager()
```

After `app.state.runtime = runtime`, add:

```python
    app.state.console = console
```

Immediately before the `@app.get("/")` route, include the console router:

```python
    app.include_router(make_console_router(config, runtime, console))
```

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_console_routes.py -v`
Expected: PASS (9 passed)

- [ ] **Step 6: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (M0 + M1a + new console tests).

- [ ] **Step 7: Commit**

```bash
git add junior_sysadmin/console.py junior_sysadmin/app.py tests/test_console_routes.py
git commit -m "feat: console HTTP routes (meta, screenshot, video, input) + injection

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Console WebSocket (frame fan-out + input)

The live channel: pushes JPEG frames (and status) to each viewer from the shared upstream, and forwards key/mouse messages back. N viewers attach to one VM's session.

**Files:**
- Modify: `junior_sysadmin/console.py` (add the WS route to the router)
- Test: `tests/test_console_ws.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_console_ws.py
import json

import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeRuntime, FakeVNCClient


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    console = ConsoleManager(client_factory=FakeVNCClient)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    client.post(f"/api/projects/corp-lab/goldens/{gid}/start")
    return client, rt, console, gid


def _ws_url(gid):
    return f"/api/projects/corp-lab/goldens/{gid}/console/ws"


def test_ws_pushes_status_then_a_frame(ctx):
    client, rt, console, gid = ctx
    with client.websocket_connect(_ws_url(gid)) as ws:
        # First a status text message...
        first = ws.receive_json()
        assert first["type"] == "status"
        # ...then bump the upstream framebuffer and expect a binary JPEG frame.
        console.get(gid).bump()
        frame = ws.receive_bytes()
        assert frame.startswith(b"\xff\xd8")


def test_ws_forwards_key_and_mouse_input(ctx):
    client, rt, console, gid = ctx
    with client.websocket_connect(_ws_url(gid)) as ws:
        ws.receive_json()  # drain initial status
        ws.send_json({"type": "key", "keysym": 0xFF0D, "down": True})
        ws.send_json({"type": "mouse", "x": 12, "y": 34, "buttons": 1})
        # give the receive loop a moment to process
        import time
        time.sleep(0.2)
    assert (0xFF0D, True) in console.get(gid).keys
    assert (12, 34, 1) in console.get(gid).pointers


def test_ws_closes_when_builder_not_running(ctx):
    client, rt, console, gid = ctx
    # stop the builder; the WS should refuse/close
    client.post(f"/api/projects/corp-lab/goldens/{gid}/stop", json={"force": True})
    with pytest.raises(Exception):
        with client.websocket_connect(_ws_url(gid)) as ws:
            ws.receive_json()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_console_ws.py -v`
Expected: FAIL — the WS route doesn't exist yet (connection rejected / 404).

- [ ] **Step 3: Add the WebSocket route inside `make_console_router`**

Add these imports to `console.py`:

```python
import asyncio
import json
from fastapi import WebSocket, WebSocketDisconnect
```

Inside `make_console_router`, before `return router`, add:

```python
    @router.websocket(base + "/ws")
    async def console_ws(websocket: WebSocket, slug: str, gid: str):
        root = config.workspace_root / "projects" / slug
        if not sessions.is_running(root, gid, runtime):
            await websocket.close(code=4409, reason="builder not running")
            return
        session = sessions.read_session(root, gid)
        client = console.get_or_connect(gid, "127.0.0.1", session["vnc_port"])
        await websocket.accept()

        async def push():
            last_ver, last_status = -1, None
            try:
                while client.alive:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_console_ws.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/console.py tests/test_console_ws.py
git commit -m "feat: console WebSocket fan-out (JPEG frames + status + input)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: Tear down consoles on stop/delete

Closing a builder (or deleting a golden) must close its console session so the upstream connection doesn't linger.

**Files:**
- Modify: `junior_sysadmin/app.py` (stop/delete routes call `console.close`)
- Test: `tests/test_console_teardown.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_console_teardown.py
import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.console import ConsoleManager
from tests.fakes import FakeRuntime, FakeVNCClient


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    console = ConsoleManager(client_factory=FakeVNCClient)
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, console, gid


def test_stop_closes_console(ctx):
    client, rt, console, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/start")
    # open a console session
    client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    upstream = console.get(gid)
    assert upstream is not None

    client.post(f"/api/projects/corp-lab/goldens/{gid}/stop", json={"force": True})
    assert upstream.disconnected is True
    assert console.get(gid) is None


def test_delete_closes_console(ctx):
    client, rt, console, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/start")
    client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert console.get(gid) is not None
    client.post(f"/api/projects/corp-lab/goldens/{gid}/stop", json={"force": True})
    client.delete(f"/api/projects/corp-lab/goldens/{gid}")
    assert console.get(gid) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_console_teardown.py -v`
Expected: FAIL — after stop, `upstream.disconnected` is still False (no teardown wired).

- [ ] **Step 3: Wire `console.close` into the stop and delete routes**

In `junior_sysadmin/app.py`, in the `stop_builder` route, after the `goldens.stop_builder(...)` call (inside the try, after it returns), add `console.close(gid)`:

```python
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
```

In the `delete_golden` route, after the `goldens.delete_golden(...)` call succeeds, add `console.close(gid)`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_console_teardown.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/app.py tests/test_console_teardown.py
git commit -m "feat: close console session on builder stop/delete

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7: Vendor + adapt the browser VNCViewer

Copy the `VNCViewer` component and adapt its URL building so it targets junior_sysadmin's console base path (`…/console`) instead of the proxy's `/sessions/{id}` paths.

**Files:**
- Create: `junior_sysadmin/static/vnc-viewer.js`

- [ ] **Step 1: Vendor the viewer**

```bash
cp /home/trojo/fishtank/remote-multiplexer/vnc_proxy/static/vnc-viewer.js junior_sysadmin/static/vnc-viewer.js
```

- [ ] **Step 2: Add a `basePath` option**

In `junior_sysadmin/static/vnc-viewer.js`, in the `this._opts = Object.assign({ … })` defaults block, add `basePath: null,` (a full path like `/api/projects/<slug>/goldens/<gid>/console`).

- [ ] **Step 3: Make `_fetchMeta` honor `basePath`**

Replace the first two lines of `_fetchMeta`:

```javascript
    async _fetchMeta() {
      const url = this._opts.server + '/sessions/' + encodeURIComponent(this._sessionId);
```

with:

```javascript
    async _fetchMeta() {
      const path = this._opts.basePath
        || ('/sessions/' + encodeURIComponent(this._sessionId));
      const url = this._opts.server + path;
```

- [ ] **Step 4: Make `_connectWs` honor `basePath`**

In `_connectWs`, replace:

```javascript
      let wsUrl = wsScheme + '//' + wsHost +
                  '/sessions/' + encodeURIComponent(this._sessionId) + '/ws';
```

with:

```javascript
      const wsPath = this._opts.basePath
        ? this._opts.basePath + '/ws'
        : '/sessions/' + encodeURIComponent(this._sessionId) + '/ws';
      let wsUrl = wsScheme + '//' + wsHost + wsPath;
```

- [ ] **Step 5: Syntax sanity check**

Run (node optional): `node --check junior_sysadmin/static/vnc-viewer.js && echo "js ok" || echo "node unavailable — skip"`
Expected: `js ok` (or skip if node is unavailable).

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/static/vnc-viewer.js
git commit -m "feat: vendor VNCViewer, add configurable basePath for console routes

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8: Console in the goldens UI

A "Console" button on a running golden opens an embedded `VNCViewer` (with a Ctrl+Alt+Del toolbar) wired to that golden's console base path.

**Files:**
- Modify: `junior_sysadmin/static/index.html`, `junior_sysadmin/static/app.js`, `junior_sysadmin/static/style.css`

- [ ] **Step 1: Add a console container + the viewer script to `index.html`**

Add the viewer script tag in `<head>` or before `app.js` at the end of `<body>`:

```html
    <script src="/static/vnc-viewer.js"></script>
```

Add a console panel section after the Goldens panel:

```html
      <section class="panel hidden" id="console-panel">
        <h2 id="console-title">Console</h2>
        <button id="console-close" type="button">Close console</button>
        <div id="console-host" class="console-host"></div>
      </section>
```

- [ ] **Step 2: Wire the Console button in `app.js`**

In `refreshGoldens()`, inside the `if (g.running)` block (where the Stop button is added), also add a Console button:

```javascript
    if (g.running) {
      actions.append(mk("Stop", async () => { await goldenApi.stop(selectedSlug, g.id); refreshGoldens(); }));
      actions.append(mk("Console", () => openConsole(selectedSlug, g.id, g.name)));
    }
```

Append the console open/close logic to `app.js`:

```javascript
// --- console ---
let activeViewer = null;

function openConsole(slug, gid, name) {
  closeConsole();
  document.getElementById("console-panel").classList.remove("hidden");
  document.getElementById("console-title").textContent = `Console — ${name}`;
  activeViewer = new VNCViewer("#console-host", {
    basePath: `/api/projects/${slug}/goldens/${gid}/console`,
    toolbar: true,
  });
}

function closeConsole() {
  if (activeViewer) { activeViewer.destroy(); activeViewer = null; }
  document.getElementById("console-panel").classList.add("hidden");
}

document.getElementById("console-close").addEventListener("click", closeConsole);
```

- [ ] **Step 3: Add CSS for the console host in `style.css`**

```css
.console-host { width: 100%; height: 540px; background: #000; margin-top: 0.5rem; }
```

- [ ] **Step 4: Manual verification (real QEMU console end to end)**

This needs a small bootable image so the framebuffer has content. Use QEMU's built-in firmware menu (no OS needed) — a blank disk + the builder boots to the SeaBIOS/iPXE screen, which renders pixels.

```bash
cd /home/trojo/fishtank/junior_sysadmin
printf 'dummy' > /tmp/js_m1b.iso
JR_WORKSPACE=/tmp/js_m1b_ws JR_DB=/tmp/js_m1b.db JR_PORT=8803 .venv/bin/python -m junior_sysadmin &
SERVER_PID=$!
sleep 2
curl -s -X POST localhost:8803/api/projects -H 'content-type: application/json' -d '{"name":"Demo"}' >/dev/null
GID=$(curl -s -X POST localhost:8803/api/projects/demo/goldens -H 'content-type: application/json' -d '{"name":"WinXP","install_iso":"/tmp/js_m1b.iso","disk_size_gb":1}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')
curl -s -X POST localhost:8803/api/projects/demo/goldens/$GID/start >/dev/null
sleep 3
echo "--- console meta ---"; curl -s localhost:8803/api/projects/demo/goldens/$GID/console
echo; echo "--- screenshot bytes ---"; curl -s localhost:8803/api/projects/demo/goldens/$GID/console/screenshot -o /tmp/js_m1b_shot.jpg -w "%{http_code} %{size_download} bytes\n"; file /tmp/js_m1b_shot.jpg
curl -s -X POST localhost:8803/api/projects/demo/goldens/$GID/stop -H 'content-type: application/json' -d '{"force":true}' >/dev/null
kill $SERVER_PID 2>/dev/null; pkill -f "junior:" 2>/dev/null
rm -rf /tmp/js_m1b_ws /tmp/js_m1b.db /tmp/js_m1b.iso /tmp/js_m1b_shot.jpg
```

Expected: meta returns `{"id":…,"name":"WinXP","width":…,"height":…,"status":"connected"}`; screenshot returns HTTP 200 with a non-trivial JPEG (`file` reports "JPEG image data"). Then open `http://localhost:8803/` in a browser, create/start a golden, click **Console**, and confirm the QEMU screen renders live in the page and keyboard/mouse + the Ctrl+Alt+Del button work. Stop the server and clean up.

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/static/index.html junior_sysadmin/static/app.js junior_sysadmin/static/style.css
git commit -m "feat: in-browser console for running goldens (embedded VNCViewer)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 9: Gated real-QEMU console end-to-end test

Prove the whole RFB path against real QEMU: a real `VNCClient` connects to a real QEMU VNC port, receives framebuffer updates, and the console screenshot route returns a genuine JPEG. Auto-skips without QEMU.

**Files:**
- Create: `tests/test_console_qemu.py`

- [ ] **Step 1: Write the gated test**

```python
# tests/test_console_qemu.py
"""Real-QEMU console smoke test. Skipped when qemu is absent. Verifies the
vendored VNCClient connects to a real QEMU -vnc port and produces a framebuffer,
and that the console screenshot route returns a real JPEG."""

import shutil
import time

import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.console import ConsoleManager
from junior_sysadmin.runtime import QemuRuntime

pytestmark = pytest.mark.skipif(
    shutil.which("qemu-system-x86_64") is None or shutil.which("qemu-img") is None,
    reason="qemu not installed",
)


def _wait(predicate, timeout=20.0, interval=0.2):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def test_real_console_screenshot(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    console = ConsoleManager()  # real VNCClient
    iso = tmp_path / "fake.iso"
    iso.write_text("not-a-real-iso")
    client = TestClient(create_app(cfg, runtime=QemuRuntime(), console=console))
    try:
        client.post("/api/projects", json={"name": "Demo"})
        gid = client.post("/api/projects/demo/goldens",
                          json={"name": "WinXP", "install_iso": str(iso),
                                "disk_size_gb": 1}).json()["id"]
        client.post(f"/api/projects/demo/goldens/{gid}/start")

        # The builder boots to firmware (no bootable media) and QEMU serves VNC.
        # Open the console (lazily connects the upstream VNCClient) and wait for
        # the framebuffer to populate.
        meta = client.get(f"/api/projects/demo/goldens/{gid}/console")
        assert meta.status_code == 200

        upstream = console.get(gid)
        assert upstream is not None
        assert _wait(lambda: upstream.connected and upstream.version > 0), \
            "VNC framebuffer never populated"

        r = client.get(f"/api/projects/demo/goldens/{gid}/console/screenshot")
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/jpeg"
        assert r.content.startswith(b"\xff\xd8") and len(r.content) > 1000
    finally:
        client.post(f"/api/projects/demo/goldens/{gid}/stop",
                    json={"force": True})
        console.close_all()
```

- [ ] **Step 2: Run the gated test (QEMU is installed here)**

Run: `.venv/bin/python -m pytest tests/test_console_qemu.py -v`
Expected: PASS (1 passed). If it fails, capture the real cause (check the builder run log under the temp workspace's `run/*.log`); the most likely issue is the framebuffer needing the non-incremental first update — the vendored client already requests a full update on connect, so a real frame should arrive within the timeout. Do not weaken the assertion; report the actual error.

- [ ] **Step 3: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green (including this real-QEMU test).

- [ ] **Step 4: Commit**

```bash
git add tests/test_console_qemu.py
git commit -m "test: gated real-QEMU console end-to-end (VNCClient frame + screenshot)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Run the full suite (incl. gated real-QEMU tests)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass (M0 + M1a + M1b unit tests + real-QEMU smoke/console tests).

- [ ] **Confirm clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

`PLAN.md` *Console and Display* + *Stack* (vendored multiplexer):

| Requirement | Task(s) |
|-------------|---------|
| Vendored pure-Python RFB `VNCClient` (JPEG frames) | Task 1 |
| One upstream connection per VM, fanned out to N viewers | Task 2 (`ConsoleManager` shared client), Task 5 (per-viewer push loop) |
| Sessions keyed by VM id, dynamic/ad-hoc (not YAML), loopback | Task 2 + Task 4 (`_resolve_client` via run-file `vnc_port`) |
| Torn down on stop / runtime-stop | Task 6 (stop/delete close), Task 4 (`_resolve_client` closes when not running) |
| JPEG-over-WebSocket | Task 5 |
| Screenshot (JPEG/PNG) + MJPEG video | Task 4 |
| Input injection: key / mouse / type / click | Task 3 (helpers) + Task 4 (routes) + Task 5 (WS key/mouse) |
| Free-for-all input | Task 5 (WS forwards from any client) |
| Browser `VNCViewer`, Ctrl+Alt+Del | Task 7 (vendored), Task 8 (embedded with toolbar) |
| FastAPI + websockets backend; no auth (loopback) | Tasks 1/4/5 (auth/YAML/CORS dropped) |
| Real-QEMU verification | Task 9 |

**Deliberately deferred (not in M1b):**
- Multi-VM **grid/wall dashboard** + screenshots-for-unfocused / WS-for-focused scaling → **M3**.
- **Bulk power** + multi-select + QMP power buttons in the panel → **M3** (M1b keeps the single embedded console + existing per-golden start/stop).
- Slots / management-VM consoles → light up automatically in M2/M4 (the console is VM-id-keyed; only the route prefix differs).
- One-controller/N-viewer input lock → later option (v1 is free-for-all).
- Stale-console pruning beyond stop/delete + lazy refusal (e.g. a periodic sweep) → later if needed.
