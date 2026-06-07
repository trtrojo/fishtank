from junior_sysadmin.models import (
    DRAFT,
    FINALIZING,
    READY,
    Builder,
    Golden,
    Hardware,
    QemuOpts,
)


def _draft_golden() -> Golden:
    return Golden(
        id="gld_01",
        name="WinXP Corp",
        slug="winxp-corp",
        state=DRAFT,
        generalized=False,
        disk=None,
        hardware=Hardware(ram_mb=512, cpu=1, display="1024x768"),
        qemu=QemuOpts(nic_model="rtl8139", disk_bus="ide", extra_args=[]),
        answer_template=None,
        builder=Builder(build_id="bld_01", disk="builds/bld_01/disk.qcow2",
                        install_iso="isos/winxp.iso", nat=False),
    )


def test_lifecycle_constants():
    assert (DRAFT, FINALIZING, READY) == ("draft", "finalizing", "ready")


def test_roundtrip_draft():
    g = _draft_golden()
    assert Golden.from_dict(g.to_dict()) == g


def test_roundtrip_ready_no_builder():
    g = Golden(
        id="gld_02", name="Win2003", slug="win2003", state=READY,
        generalized=True, disk="goldens/win2003.qcow2",
        hardware=Hardware(), qemu=QemuOpts(), answer_template=None, builder=None,
    )
    d = g.to_dict()
    assert d["disk"] == "goldens/win2003.qcow2"
    assert d["builder"] is None
    assert Golden.from_dict(d) == g


def test_defaults():
    hw = Hardware()
    assert (hw.ram_mb, hw.cpu, hw.display) == (512, 1, "1024x768")
    q = QemuOpts()
    assert (q.nic_model, q.disk_bus, q.extra_args) == ("rtl8139", "ide", [])


def test_answer_template_is_opaque_passthrough():
    g = _draft_golden()
    g.answer_template = {"mount_format": "floppy",
                         "files": [{"name": "sysprep.inf", "content": "x"}]}
    assert Golden.from_dict(g.to_dict()).answer_template == g.answer_template
