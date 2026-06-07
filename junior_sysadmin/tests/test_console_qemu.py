"""Real-QEMU console smoke test. Skipped when qemu is absent. Verifies the
vendored VNCClient connects to a real QEMU -vnc port and produces a framebuffer,
the console screenshot route returns a real JPEG, and a real JPEG frame is
delivered over the WebSocket (the path the browser VNCViewer uses)."""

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


@pytest.fixture
def running_builder(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    console = ConsoleManager()  # real VNCClient
    iso = tmp_path / "fake.iso"
    iso.write_text("not-a-real-iso")
    client = TestClient(create_app(cfg, runtime=QemuRuntime(), console=console))
    client.post("/api/projects", json={"name": "Demo"})
    gid = client.post("/api/projects/demo/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 1}).json()["id"]
    client.post(f"/api/projects/demo/goldens/{gid}/start")
    yield client, console, gid
    client.post(f"/api/projects/demo/goldens/{gid}/stop", json={"force": True})
    console.close_all()


def test_real_console_screenshot(running_builder):
    client, console, gid = running_builder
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


def test_real_console_websocket_frame(running_builder):
    client, console, gid = running_builder
    # Open the console (lazily connects the upstream) and wait for a real frame.
    meta = client.get(f"/api/projects/demo/goldens/{gid}/console")
    assert meta.status_code == 200
    upstream = console.get(gid)
    assert upstream is not None
    assert _wait(lambda: upstream.connected and upstream.version > 0), \
        "VNC framebuffer never populated"

    with client.websocket_connect(
            f"/api/projects/demo/goldens/{gid}/console/ws") as ws:
        # Drain text status messages until a binary JPEG frame arrives.
        # NOTE: ws.receive() blocks; the deadline bounds the no-binary-frame
        # case, not a total server stall (the push loop sends continuously).
        got_jpeg = False
        deadline = time.time() + 15
        while time.time() < deadline:
            msg = ws.receive()
            if "bytes" in msg and msg["bytes"]:
                assert msg["bytes"].startswith(b"\xff\xd8")
                got_jpeg = True
                break
        assert got_jpeg, "no JPEG frame received over the websocket"
