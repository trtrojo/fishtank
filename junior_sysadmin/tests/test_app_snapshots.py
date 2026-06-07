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
    iso = tmp_path / "x.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt))
    client.post("/api/projects", json={"name": "Corp Lab"})
    mid = client.post("/api/projects/corp-lab/managements",
                      json={"name": "dc01", "install_iso": str(iso)}).json()["id"]
    return client, rt, mid


def _snap(client, mid, label):
    return client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots",
                       json={"label": label})


def test_create_snapshot_sets_current_parent(ctx):
    client, rt, mid = ctx
    r = _snap(client, mid, "clean")
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["parent"] is None
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert m["current_parent"] == sid
    assert [s["id"] for s in m["snapshots"]] == [sid]


def test_restore_branches(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    r = client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    assert r.status_code == 200 and r.json()["current_parent"] == a
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert {s["id"] for s in m["snapshots"]} == {a, b}


def test_snapshot_requires_stopped(ctx):
    client, rt, mid = ctx
    client.post(f"/api/projects/corp-lab/managements/{mid}/start")
    assert _snap(client, mid, "x").status_code == 409


def test_restore_unknown_snapshot_404(ctx):
    client, rt, mid = ctx
    r = client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/snp_x/restore")
    assert r.status_code == 404


def test_snapshot_missing_project_404(ctx):
    client, rt, mid = ctx
    r = client.post("/api/projects/nope/managements/m/snapshots", json={"label": "a"})
    assert r.status_code == 404


def test_delete_leaf_snapshot(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}")
    assert r.status_code == 204
    m = client.get(f"/api/projects/corp-lab/managements/{mid}").json()
    assert [s["id"] for s in m["snapshots"]] == [a]


def test_delete_snapshot_with_children_409(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    _snap(client, mid, "b")            # child of a; current_parent advances to b
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}")
    assert r.status_code == 409


def test_protect_blocks_delete_then_unprotect_allows(ctx):
    client, rt, mid = ctx
    a = _snap(client, mid, "a").json()["id"]
    b = _snap(client, mid, "b").json()["id"]
    client.post(f"/api/projects/corp-lab/managements/{mid}/snapshots/{a}/restore")
    r = client.patch(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}",
                     json={"protected": True})
    assert r.status_code == 200 and r.json()["protected"] is True
    assert client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}").status_code == 409
    client.patch(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}",
                 json={"protected": False})
    assert client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/{b}").status_code == 204


def test_delete_unknown_snapshot_404(ctx):
    client, rt, mid = ctx
    r = client.delete(f"/api/projects/corp-lab/managements/{mid}/snapshots/snp_x")
    assert r.status_code == 404
