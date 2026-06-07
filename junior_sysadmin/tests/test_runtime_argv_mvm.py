from junior_sysadmin.runtime import LaunchSpec, build_qemu_argv


def _spec(**kw):
    base = dict(name="junior:mvm_01", disk="/lab/management/dc01/active.qcow2",
                vnc_display=4, qmp_path="/lab/run/mvm_01.qmp")
    base.update(kw)
    return LaunchSpec(**base)


def _pairs(argv):
    return list(zip(argv, argv[1:]))


def test_inner_plus_external_user_nic():
    argv = build_qemu_argv(_spec(inner_mcast="239.1.2.3", inner_port=9999,
                                 mac="52:54:0c:22:80:01", nic_model="rtl8139",
                                 external_nic="user"))
    assert ("-netdev", "socket,id=n0,mcast=239.1.2.3:9999") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=n0,mac=52:54:0c:22:80:01") in _pairs(argv)
    assert ("-netdev", "user,id=ext0") in _pairs(argv)
    assert ("-device", "rtl8139,netdev=ext0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_external_only():
    argv = build_qemu_argv(_spec(external_nic="user"))
    assert ("-netdev", "user,id=ext0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_no_nics_still_nic_none():
    argv = build_qemu_argv(_spec())
    assert ("-nic", "none") in _pairs(argv)


def test_golden_builder_nat_still_works():
    argv = build_qemu_argv(_spec(nat=True))
    assert ("-netdev", "user,id=net0") in _pairs(argv)
    assert ("-nic", "none") not in _pairs(argv)


def test_slot_inner_only_still_works():
    argv = build_qemu_argv(_spec(inner_mcast="239.9.9.9", inner_port=5,
                                 mac="52:54:0c:22:00:01"))
    assert ("-netdev", "socket,id=n0,mcast=239.9.9.9:5") in _pairs(argv)
    assert "user,id=ext0" not in argv
    assert ("-nic", "none") not in _pairs(argv)
