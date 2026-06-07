"""Answer-media generation: turn a definition (files + mount format +
{{placeholders}}) into a mountable image (FAT12 floppy or ISO).

OS-agnostic and pure-Python: content is opaque text, substitution fills only
known {{vars}} (unknown ones stay literal). The floppy writer is hand-rolled
(no system tools); ISO uses pycdlib. Output is deterministic.
"""

from __future__ import annotations

import re
import struct
from io import BytesIO

# The initial substitution variable set (PLAN.md: Answer Media).
SUBSTITUTION_VARS = ("hostname", "mac", "slot", "index", "project", "golden")

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


class AnswerMediaError(Exception):
    pass


def render(content: str, variables: dict) -> str:
    """Replace known {{var}} placeholders; leave unknown ones literal."""
    def sub(m: "re.Match") -> str:
        key = m.group(1)
        return str(variables[key]) if key in variables else m.group(0)
    return _PLACEHOLDER.sub(sub, content)


def render_files(files: list[dict], variables: dict) -> list[tuple[str, bytes]]:
    """Render each file's content and encode UTF-8. files: [{name, content}]."""
    return [(f["name"], render(f["content"], variables).encode("utf-8"))
            for f in files]


# ── FAT12 1.44 MB floppy ────────────────────────────────────────────
_SECTOR = 512
_TOTAL_SECTORS = 2880
_RESERVED = 1
_NUM_FATS = 2
_SECTORS_PER_FAT = 9
_ROOT_ENTRIES = 224
_ROOT_SECTORS = _ROOT_ENTRIES * 32 // _SECTOR            # 14
_DATA_START = _RESERVED + _NUM_FATS * _SECTORS_PER_FAT + _ROOT_SECTORS  # 33
_DATA_CLUSTERS = _TOTAL_SECTORS - _DATA_START            # 2847
_MEDIA = 0xF0
_EOC = 0xFFF                                              # end-of-chain
_FIXED_DATE = 0x0021                                     # 1980-01-01


def _set_fat12(fat: bytearray, cluster: int, value: int) -> None:
    off = cluster + cluster // 2                          # cluster * 1.5
    if cluster & 1:
        fat[off] = (fat[off] & 0x0F) | ((value << 4) & 0xF0)
        fat[off + 1] = (value >> 4) & 0xFF
    else:
        fat[off] = value & 0xFF
        fat[off + 1] = (fat[off + 1] & 0xF0) | ((value >> 8) & 0x0F)


def _get_fat12(fat: bytes, cluster: int) -> int:
    off = cluster + cluster // 2
    if cluster & 1:
        return (fat[off] >> 4) | (fat[off + 1] << 4)
    return fat[off] | ((fat[off + 1] & 0x0F) << 8)


def _split_83(name: str) -> tuple[bytes, bytes]:
    base, dot, ext = name.rpartition(".")
    if not dot:
        base, ext = name, ""
    base, ext = base.upper(), ext.upper()
    if not base or base.startswith(".") or len(base) > 8 or len(ext) > 3:
        raise AnswerMediaError(f"filename {name!r} is not 8.3 compatible")
    try:
        return base.ljust(8).encode("ascii"), ext.ljust(3).encode("ascii")
    except UnicodeEncodeError:
        raise AnswerMediaError(f"filename {name!r} is not ASCII")


def _require_unique_names(files: list[tuple[str, bytes]]) -> None:
    seen: set[str] = set()
    for name, _ in files:
        key = name.lower()
        if key in seen:
            raise AnswerMediaError(f"duplicate answer-media filename: {name!r}")
        seen.add(key)


def build_floppy(files: list[tuple[str, bytes]],
                 volume_label: str = "ANSWER") -> bytes:
    """Build a 1.44 MB FAT12 floppy image containing `files` [(name, bytes)] in
    the root directory (8.3 names only). Deterministic. Raises AnswerMediaError
    on a non-8.3 name or when content exceeds the ~1.39 MB data area."""
    _require_unique_names(files)
    image = bytearray(_TOTAL_SECTORS * _SECTOR)

    # Boot sector / BPB
    bs = bytearray(_SECTOR)
    bs[0:3] = b"\xeb\x3c\x90"
    bs[3:11] = b"MSDOS5.0"
    struct.pack_into("<H", bs, 11, _SECTOR)
    bs[13] = 1                                            # sectors/cluster
    struct.pack_into("<H", bs, 14, _RESERVED)
    bs[16] = _NUM_FATS
    struct.pack_into("<H", bs, 17, _ROOT_ENTRIES)
    struct.pack_into("<H", bs, 19, _TOTAL_SECTORS)
    bs[21] = _MEDIA
    struct.pack_into("<H", bs, 22, _SECTORS_PER_FAT)
    struct.pack_into("<H", bs, 24, 18)                   # sectors/track
    struct.pack_into("<H", bs, 26, 2)                    # heads
    bs[38] = 0x29                                         # ext boot signature
    struct.pack_into("<I", bs, 39, 0)                    # volume id (fixed)
    bs[43:54] = volume_label.upper()[:11].ljust(11).encode("ascii")
    bs[54:62] = b"FAT12   "
    bs[510], bs[511] = 0x55, 0xAA
    image[0:_SECTOR] = bs

    fat = bytearray(_SECTORS_PER_FAT * _SECTOR)
    _set_fat12(fat, 0, 0xF00 | _MEDIA)                   # 0xFF0
    _set_fat12(fat, 1, _EOC)

    root = bytearray(_ROOT_SECTORS * _SECTOR)
    next_cluster = 2
    entry = 0
    for name, content in files:
        if entry >= _ROOT_ENTRIES:
            raise AnswerMediaError("too many files for floppy root directory")
        n8, e3 = _split_83(name)
        size = len(content)
        nclusters = (size + _SECTOR - 1) // _SECTOR
        first = next_cluster if nclusters else 0
        for i in range(nclusters):
            c = next_cluster
            next_cluster += 1
            if c - 2 >= _DATA_CLUSTERS:
                raise AnswerMediaError("content exceeds floppy capacity")
            _set_fat12(fat, c, _EOC if i == nclusters - 1 else c + 1)
            seg = content[i * _SECTOR:(i + 1) * _SECTOR]
            doff = (_DATA_START + (c - 2)) * _SECTOR
            image[doff:doff + len(seg)] = seg
        e = bytearray(32)
        e[0:8] = n8
        e[8:11] = e3
        e[11] = 0x20                                      # archive attr
        struct.pack_into("<H", e, 16, _FIXED_DATE)       # create date
        struct.pack_into("<H", e, 18, _FIXED_DATE)       # access date
        struct.pack_into("<H", e, 24, _FIXED_DATE)       # write date
        struct.pack_into("<H", e, 26, first)             # first cluster (low)
        struct.pack_into("<I", e, 28, size)
        root[entry * 32:entry * 32 + 32] = e
        entry += 1

    fat1 = _RESERVED * _SECTOR
    fat2 = (_RESERVED + _SECTORS_PER_FAT) * _SECTOR
    root_off = (_RESERVED + _NUM_FATS * _SECTORS_PER_FAT) * _SECTOR
    image[fat1:fat1 + len(fat)] = fat
    image[fat2:fat2 + len(fat)] = fat
    image[root_off:root_off + len(root)] = root
    return bytes(image)


def read_floppy(image: bytes) -> dict[str, bytes]:
    """Parse a FAT12 image back into {lowercase filename: content}."""
    fat = image[_RESERVED * _SECTOR:_RESERVED * _SECTOR + _SECTORS_PER_FAT * _SECTOR]
    root_off = (_RESERVED + _NUM_FATS * _SECTORS_PER_FAT) * _SECTOR
    files: dict[str, bytes] = {}
    for i in range(_ROOT_ENTRIES):
        e = image[root_off + i * 32:root_off + i * 32 + 32]
        if e[0] == 0x00:
            break
        if e[0] == 0xE5 or (e[11] & 0x08):               # deleted / volume label
            continue
        name = e[0:8].decode("ascii").rstrip()
        ext = e[8:11].decode("ascii").rstrip()
        fname = name + ("." + ext if ext else "")
        first = struct.unpack_from("<H", e, 26)[0]
        size = struct.unpack_from("<I", e, 28)[0]
        data = bytearray()
        c = first
        while size > 0 and 2 <= c < 0xFF0 and len(data) < size:
            doff = (_DATA_START + (c - 2)) * _SECTOR
            data += image[doff:doff + _SECTOR]
            c = _get_fat12(fat, c)
        files[fname.lower()] = bytes(data[:size])
    return files


# ── ISO 9660 + Joliet ───────────────────────────────────────────────
def build_iso(files: list[tuple[str, bytes]], volume_id: str = "ANSWER") -> bytes:
    """Build an ISO9660+Joliet image containing `files` [(name, bytes)] at the
    root. Joliet preserves the real (lowercase/long) filenames."""
    _require_unique_names(files)
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=3, joliet=3, vol_ident=volume_id)
    try:
        for name, content in files:
            iso_path = "/" + name.upper() + ";1"         # ISO9660 identifier
            try:
                iso.add_fp(BytesIO(content), len(content), iso_path,
                           joliet_path="/" + name)
            except AnswerMediaError:
                raise
            except Exception as exc:
                raise AnswerMediaError(
                    f"invalid answer-media filename {name!r}: {exc}") from exc
        out = BytesIO()
        iso.write_fp(out)
    finally:
        iso.close()
    return out.getvalue()


def read_iso_file(image: bytes, joliet_path: str) -> bytes:
    """Extract one file from an ISO by its Joliet path (e.g. '/sysprep.inf')."""
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.open_fp(BytesIO(image))
    try:
        out = BytesIO()
        iso.get_file_from_iso_fp(out, joliet_path=joliet_path)
    finally:
        iso.close()
    return out.getvalue()


# ── dispatch ────────────────────────────────────────────────────────
_MEDIA_FILENAMES = {"floppy": "answer.img", "iso": "answer.iso"}


def media_filename(mount_format: str) -> str:
    try:
        return _MEDIA_FILENAMES[mount_format]
    except KeyError:
        raise AnswerMediaError(f"unknown mount_format {mount_format!r}")


def build_media(files: list[dict], mount_format: str, variables: dict) -> bytes:
    """Render {{vars}} into each file, then build the chosen image format."""
    rendered = render_files(files, variables)
    if mount_format == "floppy":
        return build_floppy(rendered)
    if mount_format == "iso":
        return build_iso(rendered)
    raise AnswerMediaError(f"unknown mount_format {mount_format!r}")
