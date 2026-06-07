from junior_sysadmin.runtime import LaunchSpec, build_qemu_argv


def _spec(**kw):
    base = dict(name="junior:slt_01", disk="/lab/slots/ws01/overlay.qcow2",
                vnc_display=2, qmp_path="/lab/run/slt_01.qmp")
    base.update(kw)
    return LaunchSpec(**base)


def _pairs(argv):
    return list(zip(argv, argv[1:]))


def test_inner_net_nic_with_mac():
    argv = build_qemu_argv(_spec(inner_mcast="239.1.2.3", inner_port=12345,
                                 mac="52:54:0c:22:00:01", nic_model="rtl8139"))
    assert ("-netdev", "socket,id=n0,mcast=239.1.2.3:12345") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=n0,mac=52:54:0c:22:00:01") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_floppy_drive():
    argv = build_qemu_argv(_spec(floppy="/lab/slots/ws01/answer.img"))
    assert ("-drive", "file=/lab/slots/ws01/answer.img,if=floppy,format=raw") in _pairs(argv)


def test_cds_each_with_id():
    argv = build_qemu_argv(_spec(cds=[{"file": "/lab/slots/ws01/answer.iso", "id": "answercd"},
                                      {"file": "/lab/isos/tools.iso", "id": "launchcd"}]))
    assert ("-drive", "file=/lab/slots/ws01/answer.iso,media=cdrom,id=answercd") in _pairs(argv)
    assert ("-drive", "file=/lab/isos/tools.iso,media=cdrom,id=launchcd") in _pairs(argv)


def test_slot_does_not_boot_from_cd():
    argv = build_qemu_argv(_spec(cds=[{"file": "/x.iso", "id": "launchcd"}]))
    assert "order=dc" not in argv


def test_builder_cd_iso_new_format_with_boot():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso", cd_boot=True))
    assert ("-drive", "if=none,id=cd0,media=cdrom,file=/lab/isos/winxp.iso,read-only=on") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert ("-boot", "order=dc") in _pairs(argv)


import pytest


def test_inner_mcast_without_port_raises():
    with pytest.raises(ValueError):
        build_qemu_argv(_spec(inner_mcast="239.1.2.3"))  # inner_port defaults None


def test_inner_net_nic_without_mac_omits_mac_suffix():
    argv = build_qemu_argv(_spec(inner_mcast="239.1.2.3", inner_port=9, mac=None,
                                 nic_model="rtl8139"))
    assert ("-device", "rtl8139,netdev=n0") in _pairs(argv)
