import pytest

from junior_sysadmin import media


def test_resolve_iso_accepts_isos_file(tmp_path):
    (tmp_path / "isos").mkdir()
    (tmp_path / "isos" / "a.iso").write_text("x")
    assert media.resolve_iso(tmp_path, "isos/a.iso") == tmp_path / "isos" / "a.iso"


def test_resolve_iso_rejects_outside_isos(tmp_path):
    (tmp_path / "other.iso").write_text("x")
    with pytest.raises(media.MediaError):
        media.resolve_iso(tmp_path, "other.iso")


def test_resolve_iso_rejects_lab_escape(tmp_path):
    with pytest.raises(ValueError):
        media.resolve_iso(tmp_path, "isos/../../etc/passwd")


def test_resolve_iso_missing_file(tmp_path):
    (tmp_path / "isos").mkdir()
    with pytest.raises(media.MediaError):
        media.resolve_iso(tmp_path, "isos/nope.iso")


def test_set_field_per_kind():
    slot = {"launch_config": {}}
    media._set_field(slot, "slot", "isos/a.iso")
    assert slot["launch_config"]["cd"] == "isos/a.iso"

    mvm = {}
    media._set_field(mvm, "management", "isos/b.iso")
    assert mvm["cd"] == "isos/b.iso"

    g = {"builder": {"install_iso": "isos/old.iso"}}
    media._set_field(g, "golden", None)
    assert g["builder"]["install_iso"] is None


def test_set_field_golden_without_builder_raises():
    with pytest.raises(media.MediaError):
        media._set_field({}, "golden", "isos/a.iso")


def test_iso_mounts_groups_by_path():
    class _Lab:
        slots = [{"id": "s1", "hostname": "WS1", "launch_config": {"cd": "isos/a.iso"}}]
        management_vms = [{"id": "m1", "name": "dc01", "cd": "isos/a.iso"}]
        goldens = [{"id": "g1", "name": "w10", "builder": {"install_iso": "isos/b.iso"}}]
    mounts = media.iso_mounts(_Lab)
    assert {x["id"] for x in mounts["isos/a.iso"]} == {"s1", "m1"}
    assert mounts["isos/b.iso"][0]["id"] == "g1"
    assert "isos/none.iso" not in mounts
