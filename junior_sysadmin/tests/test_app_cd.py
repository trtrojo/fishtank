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
    c = TestClient(create_app(cfg, runtime=rt))
    c.post("/api/projects", json={"name": "Corp Lab"})
    iso = tmp_path / "win2003.iso"; iso.write_text("iso")
    mid = c.post("/api/projects/corp-lab/managements",
                 json={"name": "dc01", "install_iso": str(iso), "disk_size_gb": 20}).json()["id"]
    return c, rt, mid


def test_mount_persists_and_reports_not_live_when_stopped(ctx):
    client, rt, mid = ctx
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISODATA")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "applied_live": False}
    assert rt.media_changes == []                          # not running -> no live change
    vms = client.get("/api/projects/corp-lab/vms").json()
    assert next(v for v in vms if v["id"] == mid)["cd"] == "isos/tools.iso"


def test_mount_applies_live_when_running(ctx):
    client, rt, mid = ctx
    client.post("/api/projects/corp-lab/isos?name=tools.iso", content=b"ISODATA")
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/tools.iso"})
    assert r.json()["applied_live"] is True
    assert len(rt.media_changes) == 1
    assert rt.media_changes[0][1].endswith("isos/tools.iso")


def test_eject_sets_null_and_changes_medium_to_none(ctx):
    client, rt, mid = ctx
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": None})
    assert r.json()["applied_live"] is True
    assert rt.media_changes[-1][1] is None
    vms = client.get("/api/projects/corp-lab/vms").json()
    assert next(v for v in vms if v["id"] == mid)["cd"] is None


def test_mount_missing_iso_400(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": mid, "iso": "isos/ghost.iso"})
    assert r.status_code == 400


def test_unknown_vm_404(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/corp-lab/cd",
                    json={"kind": "management", "id": "mvm_nope", "iso": None})
    assert r.status_code == 404
