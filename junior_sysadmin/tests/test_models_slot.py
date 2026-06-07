from junior_sysadmin.models import (
    DEPLOYED,
    EMPTY,
    AnswerMedia,
    Deploy,
    Identity,
    LaunchConfig,
    Slot,
)


def _deployed_slot() -> Slot:
    return Slot(
        id="slt_01", name="ws01", hostname="WS01", golden_id="gld_01",
        state=DEPLOYED,
        identity=Identity(
            mac="52:54:0c:22:00:01", role=None,
            answer_media=AnswerMedia(mount_format="floppy",
                                     files=[{"name": "sysprep.inf", "content": "x"}]),
        ),
        launch_config=LaunchConfig(ram_mb=1024, cpu=None, display=None,
                                   cd="isos/tools.iso"),
        deploy=Deploy(overlay="slots/ws01/overlay.qcow2",
                      answer_built="slots/ws01/answer.img", first_boot_done=False),
    )


def test_lifecycle_constants():
    assert (EMPTY, DEPLOYED) == ("empty", "deployed")


def test_roundtrip_deployed():
    s = _deployed_slot()
    assert Slot.from_dict(s.to_dict()) == s


def test_roundtrip_empty_no_deploy_no_answer():
    s = Slot(
        id="slt_02", name="ws02", hostname="WS02", golden_id="gld_01", state=EMPTY,
        identity=Identity(mac="52:54:0c:22:00:02", role="dc", answer_media=None),
        launch_config=LaunchConfig(), deploy=None,
    )
    d = s.to_dict()
    assert d["deploy"] is None
    assert d["identity"]["answer_media"] is None
    assert Slot.from_dict(d) == s


def test_launch_config_defaults_are_none_inherit():
    lc = LaunchConfig()
    assert (lc.ram_mb, lc.cpu, lc.display, lc.cd) == (None, None, None, None)


def test_answer_media_files_are_opaque_passthrough():
    am = AnswerMedia(mount_format="iso",
                     files=[{"name": "a.txt", "content": "{{hostname}}", "x": 1}])
    assert AnswerMedia.from_dict(am.to_dict()).files == am.files
