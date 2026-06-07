from junior_sysadmin import sessions
from junior_sysadmin.runtime import LaunchSpec
from tests.fakes import FakeRuntime


def _spec(vm_id="gld_01"):
    return LaunchSpec(name=f"junior:{vm_id}", disk="/lab/builds/b/disk.qcow2",
                      vnc_display=0, qmp_path="")


def test_allocate_vnc_display_returns_free_port():
    d = sessions.allocate_vnc_display()
    assert isinstance(d, int) and d >= 1


def test_start_session_writes_run_file_and_launches(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    assert data["vm_id"] == "gld_01"
    assert data["pid"] in rt.alive
    assert data["marker"] == "junior:gld_01"
    assert data["vnc_port"] == 5900 + data["vnc_display"]
    assert (tmp_path / "run" / "gld_01.json").exists()
    spec = rt.launched[data["pid"]]
    assert spec.vnc_display == data["vnc_display"]
    assert spec.qmp_path.endswith("junior-gld_01.qmp")


def test_reconcile_running_when_alive_and_marker_matches(tmp_path):
    rt = FakeRuntime()
    sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.RUNNING
    assert sessions.is_running(tmp_path, "gld_01", rt) is True


def test_reconcile_stopped_and_cleans_when_process_gone(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    rt.kill(data["pid"])  # simulate crash
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "gld_01.json").exists()


def test_reconcile_stopped_when_no_session(tmp_path):
    rt = FakeRuntime()
    assert sessions.reconcile(tmp_path, "ghost", rt) == sessions.RunStatus.STOPPED


def test_reconcile_stopped_when_cmdline_marker_mismatch(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    del rt.launched[data["pid"]]  # PID alive but no longer ours
    assert sessions.reconcile(tmp_path, "gld_01", rt) == sessions.RunStatus.STOPPED
    assert not (tmp_path / "run" / "gld_01.json").exists()


def test_stop_session_force_terminates_and_cleans(tmp_path):
    rt = FakeRuntime()
    data = sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    sessions.stop_session(tmp_path, "gld_01", rt, force=True)
    assert (data["pid"], True) in rt.terminated
    assert not (tmp_path / "run" / "gld_01.json").exists()


def test_stop_session_graceful_sends_powerdown(tmp_path):
    rt = FakeRuntime()
    sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    sessions.stop_session(tmp_path, "gld_01", rt, force=False)
    assert any(cmd == "system_powerdown" for _, cmd in rt.qmp_calls)


def test_stop_session_graceful_tolerates_qmp_error(tmp_path):
    from junior_sysadmin.runtime import QmpError
    rt = FakeRuntime()
    sessions.start_session(tmp_path, "gld_01", _spec(), rt)
    rt.make_qmp_raise(QmpError("socket closed"))
    # graceful stop must swallow the QMP error and not raise
    sessions.stop_session(tmp_path, "gld_01", rt, force=False)
    assert (tmp_path / "run" / "gld_01.json").exists()  # left for reconcile


def test_sequential_starts_get_distinct_displays(tmp_path):
    rt = FakeRuntime()
    a = sessions.start_session(tmp_path, "vm_a", _spec("vm_a"), rt)
    b = sessions.start_session(tmp_path, "vm_b", _spec("vm_b"), rt)
    c = sessions.start_session(tmp_path, "vm_c", _spec("vm_c"), rt)
    displays = {a["vnc_display"], b["vnc_display"], c["vnc_display"]}
    assert len(displays) == 3                      # all distinct
    ports = {a["vnc_port"], b["vnc_port"], c["vnc_port"]}
    assert len(ports) == 3
