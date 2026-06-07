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
    iso = tmp_path / "winxp.iso"; iso.write_text("iso")
    client = TestClient(create_app(cfg, runtime=rt, console=console))
    client.post("/api/projects", json={"name": "Corp Lab"})
    gid = client.post("/api/projects/corp-lab/goldens",
                      json={"name": "WinXP", "install_iso": str(iso),
                            "disk_size_gb": 10}).json()["id"]
    return client, rt, console, gid


def _two_running_slots(client, gid):
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    ids = []
    for name in ("ws01", "ws02"):
        sid = client.post("/api/projects/corp-lab/slots",
                          json={"name": name, "hostname": name.upper(),
                                "golden_id": gid}).json()["id"]
        client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
        client.post(f"/api/projects/corp-lab/slots/{sid}/start")
        ids.append(sid)
    return ids


def test_bulk_reboot_two_slots(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "reboot",
                          "vms": [{"id": i, "kind": "slot"} for i in ids]})
    assert r.status_code == 200
    assert all(x["ok"] for x in r.json()["results"])
    assert [c["command"] for c in rt.qmp_commands].count("system_reset") == 2


def test_bulk_start_dispatches_per_kind(ctx):
    client, rt, console, gid = ctx
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "start",
                          "vms": [{"id": gid, "kind": "golden"}]})
    assert r.json()["results"][0]["ok"] is True
    assert client.get(f"/api/projects/corp-lab/goldens/{gid}").json()["running"] is True


def test_bulk_off_closes_console(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    client.get(f"/api/projects/corp-lab/slots/{ids[0]}/console")
    assert console.get(ids[0]) is not None
    client.post("/api/projects/corp-lab/power",
                json={"action": "off", "vms": [{"id": ids[0], "kind": "slot"}]})
    assert console.get(ids[0]) is None


def test_bulk_partial_failure_reports_per_vm(ctx):
    client, rt, console, gid = ctx
    ids = _two_running_slots(client, gid)
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "shutdown",
                          "vms": [{"id": ids[0], "kind": "slot"},
                                  {"id": "slt_missing", "kind": "slot"}]})
    res = {x["id"]: x for x in r.json()["results"]}
    assert res[ids[0]]["ok"] is True
    assert res["slt_missing"]["ok"] is False


def test_bulk_unknown_action_400(ctx):
    client, rt, console, gid = ctx
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "explode", "vms": []})
    assert r.status_code == 400


def test_power_missing_project_404(ctx):
    client, rt, console, gid = ctx
    r = client.post("/api/projects/nope/power",
                    json={"action": "shutdown", "vms": []})
    assert r.status_code == 404


def test_bulk_start_slot(ctx):
    client, rt, console, gid = ctx
    client.post(f"/api/projects/corp-lab/goldens/{gid}/finalize",
                json={"confirm_generalized": True})
    sid = client.post("/api/projects/corp-lab/slots",
                      json={"name": "ws01", "hostname": "WS01",
                            "golden_id": gid}).json()["id"]
    client.post(f"/api/projects/corp-lab/slots/{sid}/deploy")
    r = client.post("/api/projects/corp-lab/power",
                    json={"action": "start", "vms": [{"id": sid, "kind": "slot"}]})
    assert r.json()["results"][0]["ok"] is True
    assert client.get(f"/api/projects/corp-lab/slots/{sid}").json()["running"] is True
