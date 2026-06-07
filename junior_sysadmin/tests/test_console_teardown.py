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
    client.get(f"/api/projects/corp-lab/goldens/{gid}/console")  # open a session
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
