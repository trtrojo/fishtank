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
        first = ws.receive_json()
        assert first["type"] == "status"
        console.get(gid).bump()
        frame = ws.receive_bytes()
        assert frame.startswith(b"\xff\xd8")


def test_ws_forwards_key_and_mouse_input(ctx):
    client, rt, console, gid = ctx
    with client.websocket_connect(_ws_url(gid)) as ws:
        ws.receive_json()  # drain initial status
        ws.send_json({"type": "key", "keysym": 0xFF0D, "down": True})
        ws.send_json({"type": "mouse", "x": 12, "y": 34, "buttons": 1})
        import time
        time.sleep(0.2)
    assert (0xFF0D, True) in console.get(gid).keys
    assert (12, 34, 1) in console.get(gid).pointers


def test_ws_closes_when_builder_not_running(ctx):
    client, rt, console, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/stop", json={"force": True})
    with pytest.raises(Exception):
        with client.websocket_connect(_ws_url(gid)) as ws:
            ws.receive_json()
