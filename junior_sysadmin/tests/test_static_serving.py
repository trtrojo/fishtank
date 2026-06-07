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


def test_root_serves_built_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert '<div id="root"></div>' in res.text


def test_static_assets_mounted(client):
    html = client.get("/").text
    assert "/static/assets/" in html
