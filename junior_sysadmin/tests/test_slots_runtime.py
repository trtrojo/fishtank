import pytest

from junior_sysadmin import goldens, projects, slots
from junior_sysadmin.index import Index
from junior_sysadmin.models import DEPLOYED
from tests.fakes import FakeRuntime


@pytest.fixture
def deployed(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "winxp.iso"
    iso.write_text("iso")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    root, lab, gs = goldens._load(workspace, "corp-lab")
    gs[0].answer_template = {"mount_format": "floppy",
                             "files": [{"name": "sysprep.inf",
                                        "content": "ComputerName={{hostname}}"}]}
    goldens._save(root, lab, gs)
    goldens.finalize(workspace, "corp-lab", g.id, idx, rt, confirm_generalized=True)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.edit_slot(workspace, "corp-lab", s.id, idx,
                    launch_config={"ram_mb": 2048})
    s = slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    return workspace, idx, rt, g, s


def test_start_boots_on_inner_net_with_identity(deployed):
    workspace, idx, rt, g, s = deployed
    session = slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    spec = rt.launched[session["pid"]]
    assert spec.name == f"junior:{s.id}"
    assert spec.mac == s.identity.mac
    assert spec.inner_mcast and spec.inner_port
    assert spec.disk.endswith("slots/ws01/overlay.qcow2")
    assert spec.floppy.endswith("slots/ws01/answer.img")
    assert spec.cd_boot is False                 # slots boot the installed disk, not the CD
    assert spec.ram_mb == 2048
    assert slots.slot_status(workspace, "corp-lab", s.id, rt)["running"] is True


def test_start_marks_first_boot_done(deployed):
    workspace, idx, rt, g, s = deployed
    slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    _, lab, ss = slots._load(workspace, "corp-lab")
    assert ss[0].deploy.first_boot_done is True


def test_effective_config_inherits_golden_default(deployed):
    workspace, idx, rt, g, s = deployed
    session = slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    assert rt.launched[session["pid"]].cpu == 1


def test_start_requires_deployed(tmp_path):
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "i.iso"; iso.write_text("i")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    with pytest.raises(slots.SlotStateError):
        slots.start_slot(workspace, "corp-lab", s.id, idx, rt)


def test_stop_slot(deployed):
    workspace, idx, rt, g, s = deployed
    session = slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    slots.stop_slot(workspace, "corp-lab", s.id, idx, rt, force=True)
    assert (session["pid"], True) in rt.terminated
    assert slots.slot_status(workspace, "corp-lab", s.id, rt)["running"] is False


def test_reset_rebuilds_overlay_keeps_identity(deployed):
    workspace, idx, rt, g, s = deployed
    root = workspace / "projects" / "corp-lab"
    slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    slots.stop_slot(workspace, "corp-lab", s.id, idx, rt, force=True)
    before_mac = s.identity.mac
    out = slots.reset_slot(workspace, "corp-lab", s.id, idx, rt)
    assert out.state == DEPLOYED
    assert out.deploy.first_boot_done is False
    assert out.identity.mac == before_mac
    assert (root / out.deploy.overlay).exists()
    # rebuilt overlay still has a relative backing to the golden
    assert rt.disks[str(root / out.deploy.overlay)]["backing"] == "../../goldens/winxp.qcow2"
    assert any(e["operation"] == "slot.reset" for e in idx.list_events())


def test_reset_requires_deployed(deployed):
    workspace, idx, rt, g, s = deployed
    slots.undeploy_slot(workspace, "corp-lab", s.id, idx, rt)
    with pytest.raises(slots.SlotStateError):
        slots.reset_slot(workspace, "corp-lab", s.id, idx, rt)


def test_start_is_idempotent_when_running(deployed):
    workspace, idx, rt, g, s = deployed
    a = slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    b = slots.start_slot(workspace, "corp-lab", s.id, idx, rt)
    assert a["pid"] == b["pid"]           # returns existing session
    assert len(rt.launched) == 1          # no second launch


def test_reset_without_answer_media(tmp_path):
    # golden with NO answer template -> slot has no answer media; reset still works
    workspace = tmp_path / "workspace"
    idx = Index.open(tmp_path / "index.db")
    projects.create_project(workspace, "Corp Lab", idx)
    iso = tmp_path / "i.iso"; iso.write_text("i")
    rt = FakeRuntime()
    g = goldens.create_golden(workspace, "corp-lab", "WinXP", iso, 10, idx, rt)
    goldens.finalize(workspace, "corp-lab", g.id, idx, rt, confirm_generalized=True)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    s = slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    assert s.deploy.answer_built is None
    out = slots.reset_slot(workspace, "corp-lab", s.id, idx, rt)
    assert out.deploy.first_boot_done is False
    assert (workspace / "projects" / "corp-lab" / out.deploy.overlay).exists()
