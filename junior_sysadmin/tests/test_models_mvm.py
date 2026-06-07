from junior_sysadmin.models import Hardware, ManagementVM, QemuOpts, Snapshot


def _mvm() -> ManagementVM:
    return ManagementVM(
        id="mvm_01", name="dc01",
        active_disk="management/dc01/active.qcow2", current_parent="snp_01",
        hardware=Hardware(ram_mb=2048, cpu=2, display="1024x768"),
        qemu=QemuOpts(nic_model="rtl8139", disk_bus="ide", extra_args=[]),
        inner_nic_mac="52:54:0c:22:80:01",
        external_nic={"mode": "user"}, cd="isos/win2003.iso",
        snapshots=[Snapshot(id="snp_01", label="clean", description="",
                            disk="management/dc01/snp_01.qcow2", parent=None,
                            protected=False, created_at="2026-06-07T00:00:00Z")],
    )


def test_roundtrip_full():
    m = _mvm()
    assert ManagementVM.from_dict(m.to_dict()) == m


def test_roundtrip_minimal_no_snapshots_no_external():
    m = ManagementVM(
        id="mvm_02", name="jump", active_disk="management/jump/active.qcow2",
        current_parent=None, hardware=Hardware(), qemu=QemuOpts(),
        inner_nic_mac="52:54:0c:22:80:02", external_nic=None, cd=None,
        snapshots=[],
    )
    d = m.to_dict()
    assert d["external_nic"] is None and d["cd"] is None and d["snapshots"] == []
    assert d["current_parent"] is None
    assert ManagementVM.from_dict(d) == m


def test_snapshot_roundtrip():
    s = Snapshot(id="snp_01", label="clean", description="post-install",
                 disk="management/dc01/snp_01.qcow2", parent="snp_00",
                 protected=True, created_at="2026-06-07T00:00:00Z")
    assert Snapshot.from_dict(s.to_dict()) == s
