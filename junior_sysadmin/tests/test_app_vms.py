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
    iso = tmp_path / "winxp.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, gid


def test_vms_lists_draft_golden_builder(ctx):
    client, rt, gid = ctx
    r = client.get("/api/projects/corp-lab/vms")
    assert r.status_code == 200
    vms = r.json()
    g = [v for v in vms if v["kind"] == "golden"]
    assert len(g) == 1
    assert g[0]["id"] == gid and g[0]["name"] == "WinXP"
    assert g[0]["running"] is False


def test_vms_includes_slots_and_running_state(ctx):
    client, rt, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    client.post(f"/api/projects/corp-lab/slots/{sid}/start")
    vms = client.get("/api/projects/corp-lab/vms").json()
    assert [v["kind"] for v in vms] == ["slot"]   # finalized golden has no builder
    slot = vms[0]
    assert slot["id"] == sid and slot["running"] is True
    assert slot["vnc_port"] >= 5901


def test_vms_missing_project_404(ctx):
    client, rt, gid = ctx
    assert client.get("/api/projects/nope/vms").status_code == 404
