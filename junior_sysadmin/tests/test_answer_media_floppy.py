import struct

import pytest

from junior_sysadmin.answer_media import (
    AnswerMediaError,
    build_floppy,
    read_floppy,
)


def test_floppy_is_1440k_with_boot_signature_and_media_descriptor():
    img = build_floppy([("SYSPREP.INF", b"hello")])
    assert len(img) == 1474560               # 2880 * 512
    assert img[510:512] == b"\x55\xaa"        # boot signature
    assert img[21] == 0xF0                    # media descriptor
    assert img[54:62] == b"FAT12   "          # fs type label


def test_floppy_roundtrip_single_file():
    img = build_floppy([("SYSPREP.INF", b"ComputerName=WS01\r\n")])
    files = read_floppy(img)
    assert files == {"sysprep.inf": b"ComputerName=WS01\r\n"}


def test_floppy_roundtrip_multiple_and_multicluster():
    big = b"A" * 5000           # spans multiple 512-byte clusters
    img = build_floppy([("SYSPREP.INF", b"x=1"), ("CMDLINES.TXT", big)])
    files = read_floppy(img)
    assert files["sysprep.inf"] == b"x=1"
    assert files["cmdlines.txt"] == big


def test_floppy_rejects_non_8_3_name():
    with pytest.raises(AnswerMediaError):
        build_floppy([("this_name_is_way_too_long.inf", b"x")])


def test_floppy_rejects_overflow():
    with pytest.raises(AnswerMediaError):
        build_floppy([("BIG.BIN", b"x" * 2_000_000)])  # > ~1.39 MB data area


def test_floppy_rejects_dot_prefixed_name():
    # A name whose 8.3 base starts with '.' would collide with the FAT
    # dot-entry marker (0x2E); it must be rejected.
    with pytest.raises(AnswerMediaError):
        build_floppy([("..txt", b"x")])


def test_floppy_rejects_duplicate_names():
    with pytest.raises(AnswerMediaError):
        build_floppy([("SYSPREP.INF", b"a"), ("sysprep.inf", b"b")])  # case-insensitive
