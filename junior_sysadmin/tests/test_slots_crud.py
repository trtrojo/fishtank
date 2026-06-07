import pytest

from junior_sysadmin import goldens, projects, slots
from junior_sysadmin.index import Index
from junior_sysadmin.models import EMPTY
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


def test_create_slot_empty_with_identity(env):
    workspace, idx, rt, g = env
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    assert s.state == EMPTY
    assert s.golden_id == g.id
    assert s.identity.mac.startswith("52:54:")
    assert s.deploy is None
    assert s.identity.answer_media is not None
    assert s.identity.answer_media.mount_format == "floppy"
    assert any(e["operation"] == "slot.create" for e in idx.list_events())


def test_create_slot_unique_mac_per_slot(env):
    workspace, idx, rt, g = env
    a = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    b = slots.create_slot(workspace, "corp-lab", "ws02", g.id, idx, hostname="WS02")
    assert a.identity.mac != b.identity.mac


def test_create_slot_duplicate_name_rejected(env):
    workspace, idx, rt, g = env
    slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    with pytest.raises(slots.SlotExistsError):
        slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")


def test_create_slot_unknown_golden_rejected(env):
    workspace, idx, rt, g = env
    with pytest.raises(slots.SlotError):
        slots.create_slot(workspace, "corp-lab", "ws01", "gld_nope", idx, hostname="X")


def test_edit_launch_config(env):
    workspace, idx, rt, g = env
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    out = slots.edit_slot(workspace, "corp-lab", s.id, idx,
                          launch_config={"ram_mb": 2048, "cd": "isos/tools.iso"})
    assert out.launch_config.ram_mb == 2048
    assert out.launch_config.cd == "isos/tools.iso"


def test_delete_empty_slot(env):
    workspace, idx, rt, g = env
    s = slots.create_slot(workspace, "corp-lab", "ws01", g.id, idx, hostname="WS01")
    slots.delete_slot(workspace, "corp-lab", s.id, idx, rt)
    _, lab, ss = slots._load(workspace, "corp-lab")
    assert ss == []
