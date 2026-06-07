import pytest

from junior_sysadmin.answer_media import (
    AnswerMediaError,
    build_media,
    media_filename,
    read_floppy,
    read_iso_file,
)

FILES = [{"name": "sysprep.inf", "content": "ComputerName={{hostname}}"}]
VARS = {"hostname": "WS01"}


def test_build_media_floppy_renders_and_builds():
    img = build_media(FILES, "floppy", VARS)
    assert read_floppy(img)["sysprep.inf"] == b"ComputerName=WS01"


def test_build_media_iso_renders_and_builds():
    img = build_media(FILES, "iso", VARS)
    assert read_iso_file(img, "/sysprep.inf") == b"ComputerName=WS01"


def test_build_media_unknown_format_raises():
    with pytest.raises(AnswerMediaError):
        build_media(FILES, "cdrom", VARS)


def test_media_filename():
    assert media_filename("floppy") == "answer.img"
    assert media_filename("iso") == "answer.iso"


def test_media_filename_unknown_raises():
    with pytest.raises(AnswerMediaError):
        media_filename("cdrom")
