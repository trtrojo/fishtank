from junior_sysadmin import runtime as rt
from junior_sysadmin.runtime import LaunchSpec, QemuRuntime, build_qemu_argv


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
    assert ("-vga", "virtio") in _pairs(argv)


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


def test_cd_iso_sets_medium_in_cd0():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso"))
    assert ("-drive", "if=none,id=cd0,media=cdrom,file=/lab/isos/winxp.iso,read-only=on") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert "order=dc" not in argv                      # medium present, but boot not requested


def test_empty_cd_drive_always_present():
    argv = build_qemu_argv(_spec())                    # no cd_iso
    assert ("-drive", "if=none,id=cd0,media=cdrom") in _pairs(argv)
    assert ("-device", "ide-cd,drive=cd0,id=cd0dev") in _pairs(argv)
    assert "order=dc" not in argv


def test_cd_boot_requests_boot_order():
    argv = build_qemu_argv(_spec(cd_iso="/lab/isos/winxp.iso", cd_boot=True))
    assert ("-boot", "order=dc") in _pairs(argv)


def test_usb_tablet_for_absolute_pointer():
    # A USB tablet gives the guest an absolute pointing device so the VNC
    # cursor maps 1:1 with the host instead of drifting like a relative PS/2 mouse.
    argv = build_qemu_argv(_spec())
    assert "-usb" in argv
    assert ("-device", "usb-tablet") in _pairs(argv)


def test_accel_and_extra_args():
    argv = build_qemu_argv(_spec(accel="tcg", extra_args=["-no-reboot"]))
    assert ("-accel", "tcg") in _pairs(argv)
    assert argv[-1] == "-no-reboot"


def test_tcg_has_no_cpu_host():
    argv = build_qemu_argv(_spec(accel="tcg"))
    assert "-cpu" not in argv          # host-cpu passthrough is KVM-only


def test_kvm_adds_cpu_host():
    argv = build_qemu_argv(_spec(accel="kvm"))
    assert ("-accel", "kvm") in _pairs(argv)
    assert ("-cpu", "host") in _pairs(argv)


def test_default_accel_picks_kvm_when_available(monkeypatch):
    monkeypatch.setattr(rt, "kvm_available", lambda: True)
    spec = QemuRuntime._with_default_accel(_spec())          # accel=None
    assert spec.accel == "kvm"


def test_default_accel_falls_back_to_tcg(monkeypatch):
    monkeypatch.setattr(rt, "kvm_available", lambda: False)
    spec = QemuRuntime._with_default_accel(_spec())
    assert spec.accel == "tcg"


def test_default_accel_respects_explicit_accel(monkeypatch):
    monkeypatch.setattr(rt, "kvm_available", lambda: True)
    spec = QemuRuntime._with_default_accel(_spec(accel="tcg"))
    assert spec.accel == "tcg"         # explicit choice wins


def test_default_accel_respects_extra_args_accel(monkeypatch):
    # the gated qemu tests inject "-accel tcg" via extra_args; don't override it
    monkeypatch.setattr(rt, "kvm_available", lambda: True)
    spec = QemuRuntime._with_default_accel(_spec(extra_args=["-accel", "tcg"]))
    assert spec.accel is None          # left untouched, extra_args drives it


def test_kvm_available_probe(monkeypatch):
    monkeypatch.setattr(rt.os.path, "exists", lambda p: p == "/dev/kvm")
    monkeypatch.setattr(rt.os, "access", lambda p, m: True)
    assert rt.kvm_available() is True
    monkeypatch.setattr(rt.os.path, "exists", lambda p: False)
    assert rt.kvm_available() is False


def test_custom_binary():
    argv = build_qemu_argv(_spec(), qemu_binary="/opt/qemu")
    assert argv[0] == "/opt/qemu"
