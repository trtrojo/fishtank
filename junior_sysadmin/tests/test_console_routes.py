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


def _start(client, gid):
    return client.post(f"/api/projects/corp-lab/goldens/{gid}/start").json()


def test_meta_requires_running_builder(ctx):
    client, rt, console, gid = ctx
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert r.status_code == 409


def test_meta_when_running(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == gid
    assert body["name"] == "WinXP"
    assert body["width"] == 1024 and body["height"] == 768
    assert console.get(gid) is not None


def test_screenshot_returns_jpeg(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console/screenshot")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content.startswith(b"\xff\xd8")


def test_screenshot_png(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console/screenshot?format=png")
    assert r.headers["content-type"] == "image/png"


def test_input_key_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    r = client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/key",
                    json={"keysym": 0xFF0D, "down": True})
    assert r.status_code == 200
    assert console.get(gid).keys == [(0xFF0D, True)]


def test_input_type_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/type",
                json={"text": "ab"})
    assert console.get(gid).keys == [
        (ord("a"), True), (ord("a"), False),
        (ord("b"), True), (ord("b"), False),
    ]


def test_input_click_forwarded(ctx):
    client, rt, console, gid = ctx
    _start(client, gid)
    client.post(f"/api/projects/corp-lab/goldens/{gid}/console/input/click",
                json={"x": 7, "y": 8, "button": "left"})
    assert console.get(gid).pointers[-1] == (7, 8, 0)


def test_console_missing_project_404(ctx):
    client, rt, console, gid = ctx
    r = client.get("/api/projects/nope/goldens/gld_x/console")
    assert r.status_code == 404


def test_console_409_when_session_vanishes(ctx, monkeypatch):
    client, rt, console, gid = ctx
    _start(client, gid)
    import junior_sysadmin.console as c
    # Simulate the race: is_running passes but the run file is gone.
    monkeypatch.setattr(c.sessions, "is_running",
                        lambda root, vm_id, runtime: True)
    monkeypatch.setattr(c.sessions, "read_session", lambda root, vm_id: None)
    r = client.get(f"/api/projects/corp-lab/goldens/{gid}/console")
    assert r.status_code == 409
