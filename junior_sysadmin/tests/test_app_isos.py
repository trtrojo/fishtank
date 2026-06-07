import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from tests.fakes import FakeRuntime


@pytest.fixture
def client(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    c = TestClient(create_app(cfg, runtime=FakeRuntime()))
    c.post("/api/projects", json={"name": "Corp Lab"})
    return c


def test_list_isos_empty(client):
    assert client.get("/api/projects/corp-lab/isos").json() == []


def test_upload_then_list(client):
    r = client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISO-DATA")
    assert r.status_code == 201
    assert r.json() == {"name": "tools.iso", "size": 8}
    listing = client.get("/api/projects/corp-lab/isos").json()
    assert listing == [{"name": "tools.iso", "size": 8, "mounted_by": []}]


def test_upload_rejects_traversal(client):
    r = client.post("/api/projects/corp-lab/isos?name=../escape.iso", content=b"x")
    assert r.status_code == 400


def test_upload_rejects_non_iso(client):
    r = client.post("/api/projects/corp-lab/isos?name=notes.txt", content=b"x")
    assert r.status_code == 400


def test_isos_unknown_project_404(client):
    assert client.get("/api/projects/nope/isos").status_code == 404


def test_delete_unmounted_iso(client):
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"x")
    assert client.delete("/api/projects/corp-lab/isos/tools.iso").status_code == 204
    assert client.get("/api/projects/corp-lab/isos").json() == []


def test_delete_missing_iso_404(client):
    assert client.delete("/api/projects/corp-lab/isos/ghost.iso").status_code == 404


def test_mounted_by_and_delete_guard(client, tmp_path):
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"x")
    base = tmp_path / "base.iso"; base.write_text("i")
    mid = client.post("/api/projects/corp-lab/managements",
                      json={"name": "dc01", "install_iso": str(base), "disk_size_gb": 20}).json()["id"]
    client.post("/api/projects/corp-lab/cd",
                json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    listing = client.get("/api/projects/corp-lab/isos").json()
    tools = next(i for i in listing if i["name"] == "tools.iso")
    assert tools["mounted_by"][0]["id"] == mid
    r = client.delete("/api/projects/corp-lab/isos/tools.iso")
    assert r.status_code == 409
