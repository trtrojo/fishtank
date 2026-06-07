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
    iso = tmp_path / "winxp.iso"
    iso.write_text("fake-iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    return client, rt, str(iso)


def _create(client, iso, name="WinXP"):
    return client.post("/api/projects/corp-lab/goldens",
                       json={"name": name, "install_iso": iso,
                             "disk_size_gb": 10})


def test_create_and_list_goldens(ctx):
    client, rt, iso = ctx
    r = _create(client, iso)
    assert r.status_code == 201
    gid = r.json()["id"]
    assert r.json()["state"] == "draft"

    r = client.get("/api/projects/corp-lab/goldens")
    assert r.status_code == 200
    assert [g["id"] for g in r.json()] == [gid]
    assert r.json()[0]["running"] is False


def test_create_golden_missing_project_404(ctx):
    client, rt, iso = ctx
    r = client.post("/api/projects/nope/goldens",
                    json={"name": "X", "install_iso": iso, "disk_size_gb": 10})
    assert r.status_code == 404


def test_create_golden_missing_iso_400(ctx):
    client, rt, iso = ctx
    r = client.post("/api/projects/corp-lab/goldens",
                    json={"name": "X", "install_iso": "/no/such.iso",
                          "disk_size_gb": 10})
    assert r.status_code == 400


def test_start_stop_and_status(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/start")
    assert r.status_code == 200
    assert r.json()["vnc_port"] >= 5901

    r = client.get(f"/api/projects/corp-lab/goldens/{gid}")
    assert r.json()["running"] is True

    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/stop",
                    json={"force": True})
    assert r.status_code == 200
    assert client.get(f"/api/projects/corp-lab/goldens/{gid}").json()["running"] is False


def test_finalize_requires_confirmation_409(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                    json={"confirm_generalized": False})
    assert r.status_code == 409


def test_finalize_seals_to_ready(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                    json={"confirm_generalized": True})
    assert r.status_code == 200
    assert r.json()["state"] == "ready"
    assert r.json()["disk"] == "goldens/winxp.qcow2"


def test_delete_golden(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    r = client.delete(f"/api/projects/corp-lab/goldens/{gid}")
    assert r.status_code == 204
    assert client.get("/api/projects/corp-lab/goldens").json() == []


def test_clone_to_rebuild(ctx):
    client, rt, iso = ctx
    gid = _create(client, iso).json()["id"]
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/clone",
                    json={"name": "WinXP v2"})
    assert r.status_code == 201
    assert r.json()["state"] == "draft"
    assert {g["state"] for g in client.get("/api/projects/corp-lab/goldens").json()} == {"ready", "draft"}


def test_golden_subroutes_missing_project_404(ctx):
    client, rt, iso = ctx
    assert client.get("/api/projects/nope/goldens/gld_x").status_code == 404
    assert client.post("/api/projects/nope/goldens/gld_x/start").status_code == 404
    assert client.post("/api/projects/nope/goldens/gld_x/stop",
                       json={"force": True}).status_code == 404
    assert client.post("/api/projects/nope/goldens/gld_x/finalize",
                       json={"confirm_generalized": True}).status_code == 404
    assert client.post("/api/projects/nope/goldens/gld_x/clone",
                       json={"name": "X"}).status_code == 404
    assert client.delete("/api/projects/nope/goldens/gld_x").status_code == 404


def test_create_duplicate_golden_name_409(ctx):
    client, rt, iso = ctx
    _create(client, iso)
    r = _create(client, iso)  # same name "WinXP"
    assert r.status_code == 409
