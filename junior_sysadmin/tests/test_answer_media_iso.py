import pytest

from junior_sysadmin.answer_media import AnswerMediaError, build_iso, read_iso_file


def test_iso_roundtrip_via_joliet():
    img = build_iso([("sysprep.inf", b"ComputerName=WS01\r\n"),
                     ("cmdlines.txt", b"[Commands]\r\n")])
    assert len(img) >= 2048 and len(img) % 2048 == 0   # whole ISO sectors
    assert read_iso_file(img, "/sysprep.inf") == b"ComputerName=WS01\r\n"
    assert read_iso_file(img, "/cmdlines.txt") == b"[Commands]\r\n"


def test_iso_has_iso9660_magic():
    # "CD001" appears in the Primary Volume Descriptor (sector 16, offset 1).
    img = build_iso([("sysprep.inf", b"x")])
    assert b"CD001" in img[:40000]


def test_iso_rejects_duplicate_names():
    with pytest.raises(AnswerMediaError):
        build_iso([("sysprep.inf", b"a"), ("SYSPREP.INF", b"b")])


def test_iso_rejects_invalid_filename():
    with pytest.raises(AnswerMediaError):
        build_iso([("bad name!.inf", b"x")])  # space/'!' invalid in ISO9660
