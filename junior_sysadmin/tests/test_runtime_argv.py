from junior_sysadmin.runtime import LaunchSpec, build_qemu_argv


def _spec(**kw) -> LaunchSpec:
    base = dict(name="junior:gld_01", disk="/lab/builds/b/disk.qcow2",
                vnc_display=3, qmp_path="/lab/run/gld_01.qmp")
    base.update(kw)
    return LaunchSpec(**base)


def _pairs(argv):
    """Adjacent (flag, value) pairs for easy assertions."""
    return list(zip(argv, argv[1:]))


def test_core_argv():
    argv = build_qemu_argv(_spec())
    assert argv[0] == "qemu-system-x86_64"
    assert ("-name", "junior:gld_01") in _pairs(argv)
    assert ("-m", "512") in _pairs(argv)
    assert ("-smp", "1") in _pairs(argv)
    assert ("-vnc", "127.0.0.1:3") in _pairs(argv)
    assert ("-qmp", "unix:/lab/run/gld_01.qmp,server,nowait") in _pairs(argv)
    assert ("-vga", "std") in _pairs(argv)


def test_disk_uses_bus():
    argv = build_qemu_argv(_spec(disk_bus="ide"))
    assert ("-drive", "file=/lab/builds/b/disk.qcow2,if=ide,format=qcow2") in _pairs(argv)


def test_no_nic_by_default():
    argv = build_qemu_argv(_spec())
    assert ("-nic", "none") in _pairs(argv)
    assert "-netdev" not in argv


def test_nat_adds_user_nic():
    argv = build_qemu_argv(_spec(nat=True, nic_model="rtl8139"))
    assert ("-netdev", "user,id=net0") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=net0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_cd_iso_and_boot_order():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso"))
    assert ("-drive", "file=/lab/isos/winxp.iso,media=cdrom") in _pairs(argv)
    assert ("-boot", "order=dc") in _pairs(argv)


def test_accel_and_extra_args():
    argv = build_qemu_argv(_spec(accel="tcg", extra_args=["-no-reboot"]))
    assert ("-accel", "tcg") in _pairs(argv)
    assert argv[-1] == "-no-reboot"


def test_custom_binary():
    argv = build_qemu_argv(_spec(), qemu_binary="/opt/qemu")
    assert argv[0] == "/opt/qemu"
