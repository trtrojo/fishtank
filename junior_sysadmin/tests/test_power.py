import pytest

from junior_sysadmin import power, sessions
from junior_sysadmin.runtime import LaunchSpec
from tests.fakes import FakeRuntime


def _running(tmp_path, rt, vm_id="slt_01"):
    spec = LaunchSpec(name=f"junior:{vm_id}", disk="/d.qcow2",
                      vnc_display=0, qmp_path="")
    return sessions.start_session(tmp_path, vm_id, spec, rt)


def test_shutdown_sends_system_powerdown(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "shutdown")
    assert any(c["command"] == "system_powerdown" for c in rt.qmp_commands)


def test_reboot_sends_system_reset(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "reboot")
    assert any(c["command"] == "system_reset" for c in rt.qmp_commands)


def test_pause_resume(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "pause")
    power.power_action(tmp_path, "slt_01", rt, "resume")
    cmds = [c["command"] for c in rt.qmp_commands]
    assert cmds == ["stop", "cont"]


def test_cad_sends_send_key_ctrl_alt_delete(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "cad")
    sk = [c for c in rt.qmp_commands if c["command"] == "send-key"]
    assert sk, "send-key not issued"
    data = [k["data"] for k in sk[0]["arguments"]["keys"]]
    assert data == ["ctrl", "alt", "delete"]


def test_off_terminates_and_cleans(tmp_path):
    rt = FakeRuntime(); sess = _running(tmp_path, rt)
    power.power_action(tmp_path, "slt_01", rt, "off")
    assert (sess["pid"], True) in rt.terminated
    assert sessions.read_session(tmp_path, "slt_01") is None


def test_unknown_action_raises(tmp_path):
    rt = FakeRuntime(); _running(tmp_path, rt)
    with pytest.raises(power.PowerError):
        power.power_action(tmp_path, "slt_01", rt, "explode")


def test_action_on_stopped_vm_raises(tmp_path):
    rt = FakeRuntime()
    with pytest.raises(power.PowerNotRunningError):
        power.power_action(tmp_path, "slt_01", rt, "shutdown")
