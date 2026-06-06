import pytest
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config


@pytest.fixture
def client(tmp_path):
    cfg = Config(
        workspace_root=tmp_path / "workspace",
        db_path=tmp_path / "index.db",
        host="127.0.0.1",
        port=8765,
    )
    app = create_app(cfg)
    yield TestClient(app)
    app.state.index.close()


def test_list_empty(client):
    r = client.get("/api/projects")
    assert r.status_code == 200
    assert r.json() == []


def test_create_then_list_and_get(client):
    r = client.post("/api/projects", json={"name": "Corp Lab"})
    assert r.status_code == 201
    created = r.json()
    assert created["project"]["slug"] == "corp-lab"

    r = client.get("/api/projects")
    assert [p["slug"] for p in r.json()] == ["corp-lab"]

    r = client.get("/api/projects/corp-lab")
    assert r.status_code == 200
    assert r.json()["project"]["name"] == "Corp Lab"


def test_create_duplicate_conflict(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.post("/api/projects", json={"name": "Corp Lab"})
    assert r.status_code == 409


def test_get_missing_404(client):
    r = client.get("/api/projects/nope")
    assert r.status_code == 404


def test_delete(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.delete("/api/projects/corp-lab")
    assert r.status_code == 204
    assert client.get("/api/projects").json() == []


def test_delete_missing_404(client):
    r = client.delete("/api/projects/nope")
    assert r.status_code == 404


def test_events_endpoint(client):
    client.post("/api/projects", json={"name": "Corp Lab"})
    r = client.get("/api/projects/corp-lab/events")
    assert r.status_code == 200
    ops = [e["operation"] for e in r.json()]
    assert "project.create" in ops


def test_events_missing_404(client):
    r = client.get("/api/projects/nope/events")
    assert r.status_code == 404


def test_index_rebuilt_on_startup(tmp_path):
    # A lab written directly to disk (no index) should appear after app startup.
    from junior_sysadmin import projects
    from junior_sysadmin.index import Index
    workspace = tmp_path / "workspace"
    seed_idx = Index.open(tmp_path / "seed.db")
    projects.create_project(workspace, "Seeded", seed_idx)
    seed_idx.close()

    cfg = Config(workspace_root=workspace, db_path=tmp_path / "fresh.db",
                 host="127.0.0.1", port=8765)
    client = TestClient(create_app(cfg))
    assert [p["slug"] for p in client.get("/api/projects").json()] == ["seeded"]
