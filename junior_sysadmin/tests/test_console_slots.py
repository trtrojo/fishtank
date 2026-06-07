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
    iso = tmp_path / "winxp.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    client.post(f"/api/projects/corp-lab/slots/{sid}/start")
    return client, console, sid


def test_slot_console_meta_when_running(ctx):
    client, console, sid = ctx
    r = client.get(f"/api/projects/corp-lab/slots/{sid}/console")
    assert r.status_code == 200
    assert r.json()["id"] == sid
    assert r.json()["name"] == "ws01"


def test_slot_console_screenshot(ctx):
    client, console, sid = ctx
    r = client.get(f"/api/projects/corp-lab/slots/{sid}/console/screenshot")
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")


def test_slot_console_input_key(ctx):
    client, console, sid = ctx
    client.post(f"/api/projects/corp-lab/slots/{sid}/console/input/key",
                json={"keysym": 0xFF0D, "down": True})
    assert console.get(sid).keys == [(0xFF0D, True)]


def test_slot_console_409_when_stopped(ctx):
    client, console, sid = ctx
    client.post(f"/api/projects/corp-lab/slots/{sid}/stop", json={"force": True})
    assert client.get(f"/api/projects/corp-lab/slots/{sid}/console").status_code == 409

