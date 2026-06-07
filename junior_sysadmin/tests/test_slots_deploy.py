import pytest

from junior_sysadmin import goldens, projects, slots
from junior_sysadmin.index import Index
from junior_sysadmin.models import DEPLOYED, EMPTY
from tests.fakes import FakeRuntime


@pytest.fixture
def env(tmp_path):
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
    return workspace, idx, rt, g


def _ready_golden(workspace, idx, rt, g):
    return goldens.finalize(workspace, "corp-lab", g.id, idx, rt,
                            confirm_generalized=True)


def test_deploy_requires_ready_golden(env):
    workspace, idx, rt, g = env  # golden still draft
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    with pytest.raises(slots.SlotStateError):
        slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)


def test_deploy_creates_overlay_and_answer_media(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    out = slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    root = workspace / "projects" / "corp-lab"
    assert out.state == DEPLOYED
    assert out.deploy.overlay == "slots/ws01/overlay.qcow2"
    assert (root / out.deploy.overlay).exists()
    assert out.deploy.answer_built == "slots/ws01/answer.img"
    assert (root / out.deploy.answer_built).exists()
    assert out.deploy.first_boot_done is False
    # backing is stored RELATIVE to the overlay dir (portable across relocation)
    assert rt.disks[str(root / out.deploy.overlay)]["backing"] == "../../goldens/winxp.qcow2"
    from junior_sysadmin.answer_media import read_floppy
    built = read_floppy((root / out.deploy.answer_built).read_bytes())
    assert built["sysprep.inf"] == b"ComputerName=WS01"
    assert any(e["operation"] == "slot.deploy" for e in idx.list_events())


def test_deploy_iso_answer_media(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.edit_slot(workspace, "corp-lab", s.id, idx,
                    answer_media={"mount_format": "iso",
                                  "files": [{"name": "sysprep.inf",
                                             "content": "Name={{hostname}}"}]})
    out = slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    assert out.deploy.answer_built == "slots/ws01/answer.iso"


def test_undeploy_drops_artifacts(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    root = workspace / "projects" / "corp-lab"
    out = slots.undeploy_slot(workspace, "corp-lab", s.id, idx, rt)
    assert out.state == EMPTY
    assert out.deploy is None
    assert not (root / "slots" / "ws01" / "overlay.qcow2").exists()
    assert out.identity.mac == s.identity.mac


def test_deploy_rejected_when_already_deployed(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    with pytest.raises(slots.SlotStateError):
        slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)


def test_undeploy_rejected_when_empty(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    with pytest.raises(slots.SlotStateError):
        slots.undeploy_slot(workspace, "corp-lab", s.id, idx, rt)


def test_undeploy_preserves_full_identity(env):
    workspace, idx, rt, g = env
    _ready_golden(workspace, idx, rt, g)
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.deploy_slot(workspace, "corp-lab", s.id, idx, rt)
    out = slots.undeploy_slot(workspace, "corp-lab", s.id, idx, rt)
    assert out.hostname == "WS01"
    assert out.identity.answer_media is not None      # answer media kept
    assert out.identity.mac == s.identity.mac
