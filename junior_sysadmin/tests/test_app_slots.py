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
    iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, gid


def _finalize(client, gid):
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})


def test_create_list_slot(ctx):
    client, rt, gid = ctx
    r = client.post("/api/projects/corp-lab/slots",
                    json={"name": "ws01", "hostname": "WS01", "golden_id": gid})
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["state"] == "empty"
    r = client.get("/api/projects/corp-lab/slots")
    assert [s["id"] for s in r.json()] == [sid]
    assert r.json()[0]["running"] is False


def test_deploy_requires_ready_golden_409(ctx):
    client, rt, gid = ctx
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    r = client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    assert r.status_code == 409


def test_full_lifecycle(ctx):
    client, rt, gid = ctx
    _finalize(client, gid)
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    assert client.post(f"/api/projects/corp-lab/slots/{sid}/deploy").json()["state"] == "deployed"
    assert client.post(f"/api/projects/corp-lab/slots/{sid}/start").json()["vnc_port"] >= 5901
    assert client.get(f"/api/projects/corp-lab/slots/{sid}").json()["running"] is True
    assert client.post(f"/api/projects/corp-lab/slots/{sid}/stop", json={"force": True}).status_code == 200
    assert client.post(f"/api/projects/corp-lab/slots/{sid}/reset").json()["state"] == "deployed"
    assert client.post(f"/api/projects/corp-lab/slots/{sid}/undeploy").json()["state"] == "empty"
    assert client.delete(f"/api/projects/corp-lab/slots/{sid}").status_code == 204
    assert client.get("/api/projects/corp-lab/slots").json() == []


def test_edit_slot(ctx):
    client, rt, gid = ctx
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    r = client.patch(f"/api/projects/corp-lab/slots/{sid}",
                     json={"launch_config": {"ram_mb": 2048}})
    assert r.status_code == 200
    assert r.json()["launch_config"]["ram_mb"] == 2048


def test_slot_missing_project_404(ctx):
    client, rt, gid = ctx
    assert client.get("/api/projects/nope/slots/slt_x").status_code == 404
    assert client.post("/api/projects/nope/slots/slt_x/start").status_code == 404


def test_slot_action_missing_golden_400(ctx):
    client, rt, gid = ctx
    _finalize(client, gid)
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    # Simulate the bound golden vanishing from the manifest (corruption / external edit)
    from junior_sysadmin import goldens
    ws = client.app.state.config.workspace_root
    root, lab, gs = goldens._load(ws, "corp-lab")
    goldens._save(root, lab, [])   # drop all goldens
    r = client.post(f"/api/projects/corp-lab/slots/{sid}/reset")
    assert r.status_code == 400
