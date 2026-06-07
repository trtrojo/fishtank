import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from tests.fakes import FakeRuntime


@pytest.fixture
def ctx(tmp_path):
    cfg = Config(workspace_root=tmp_path / "workspace",
                 db_path=tmp_path / "index.db", host="127.0.0.1", port=8765)
    rt = FakeRuntime()
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    return client, rt, str(iso)


def _create(client, iso, name="dc01"):
    return client.post("/api/projects/corp-lab/managements",
                       json={"name": name, "install_iso": iso, "disk_size_gb": 20,
                             "external_nic": {"mode": "user"}})


def test_create_list_management_vm(ctx):
    client, rt, iso = ctx
    r = _create(client, iso)
    assert r.status_code == 201
    mid = r.json()["id"]
    r = client.get("/api/projects/corp-lab/managements")
    assert [m["id"] for m in r.json()] == [mid]
    assert r.json()[0]["running"] is False


def test_full_lifecycle(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    assert client.post(f"/api/projects/corp-lab/managements/{mid}/start").json()["vnc_port"] >= 5901
    assert client.get(f"/api/projects/corp-lab/managements/{mid}").json()["running"] is True
    assert client.post(f"/api/projects/corp-lab/managements/{mid}/stop", json={"force": True}).status_code == 200
    assert client.delete(f"/api/projects/corp-lab/managements/{mid}").status_code == 204
    assert client.get("/api/projects/corp-lab/managements").json() == []


def test_edit_management_vm(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    r = client.patch(f"/api/projects/corp-lab/managements/{mid}",
                     json={"external_nic": None, "hardware": {"ram_mb": 4096}})
    assert r.json()["external_nic"] is None
    assert r.json()["hardware"]["ram_mb"] == 4096


def test_management_vm_appears_in_vms(ctx):
    client, rt, iso = ctx
    mid = _create(client, iso).json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    vms = client.get("/api/projects/corp-lab/vms").json()
    mgmt = [v for v in vms if v["kind"] == "management"]
    assert len(mgmt) == 1 and mgmt[0]["id"] == mid and mgmt[0]["running"] is True


def test_management_missing_project_404(ctx):
    client, rt, iso = ctx
    assert client.get("/api/projects/nope/managements/mvm_x").status_code == 404
    assert client.post("/api/projects/nope/managements/mvm_x/start").status_code == 404
