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
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    mid = client.post("/api/projects/corp-lab/managements",
                      json={"name": "dc01", "install_iso": str(iso)}).json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    return client, console, mid


def test_management_console_meta(ctx):
    client, console, mid = ctx
    r = client.get(f"/api/projects/corp-lab/managements/{mid}/console")
    assert r.status_code == 200
    assert r.json()["id"] == mid and r.json()["name"] == "dc01"


def test_management_console_screenshot(ctx):
    client, console, mid = ctx
    r = client.get(f"/api/projects/corp-lab/managements/{mid}/console/screenshot")
    assert r.status_code == 200 and r.content.startswith(b"\xff\xd8")
