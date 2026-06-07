"""Independent cross-checks: read our generated images with system tools
(mtools for FAT12, isoinfo for ISO). Skipped when the tools aren't installed."""

import shutil
import subprocess

import pytest

from junior_sysadmin.answer_media import build_floppy, build_iso

_HAVE_MTOOLS = shutil.which("mcopy") is not None and shutil.which("mdir") is not None
_HAVE_ISOINFO = shutil.which("isoinfo") is not None


@pytest.mark.skipif(not _HAVE_MTOOLS, reason="mtools not installed")
def test_floppy_readable_by_mtools(tmp_path):
    img = tmp_path / "answer.img"
    img.write_bytes(build_floppy([("SYSPREP.INF", b"ComputerName=WS01\r\n")]))
    listing = subprocess.run(["mdir", "-i", str(img), "::"],
                             capture_output=True, text=True, check=True).stdout
    assert "SYSPREP" in listing and "INF" in listing
    out = subprocess.run(["mcopy", "-i", str(img), "::SYSPREP.INF", "-"],
                         capture_output=True, check=True).stdout
    assert out == b"ComputerName=WS01\r\n"


@pytest.mark.skipif(not _HAVE_ISOINFO, reason="isoinfo not installed")
def test_iso_readable_by_isoinfo(tmp_path):
    iso = tmp_path / "answer.iso"
    iso.write_bytes(build_iso([("sysprep.inf", b"ComputerName=WS01\r\n")]))
    out = subprocess.run(["isoinfo", "-i", str(iso), "-J", "-x", "/sysprep.inf"],
                         capture_output=True, check=True).stdout
    assert out == b"ComputerName=WS01\r\n"
