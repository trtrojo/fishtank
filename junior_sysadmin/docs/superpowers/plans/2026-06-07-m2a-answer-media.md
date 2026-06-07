# M2a — Answer Media Generation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pure-Python module that turns an OS-agnostic answer-media *definition* (a set of `(filename, content)` text files + a mount format + `{{...}}` placeholders) into a mountable disk image — a FAT12 floppy (`.img`) or an ISO (`.iso`) — with per-slot substitution applied. No QEMU, no slots yet; this is the building block M2b's slot deploy will mount for first-boot specialization.

**Architecture:** One self-contained module, `junior_sysadmin/answer_media.py`. `render()` substitutes `{{var}}` placeholders; `build_floppy()` is a hand-rolled FAT12 1.44 MB writer (no system tools); `build_iso()` uses `pycdlib`; `build_media()` dispatches on the mount format after rendering. Each builder has a matching reader (`read_floppy`, `read_iso_file`) used to round-trip-verify in tests, and the formats are *also* cross-checked with the system `mtools`/`isoinfo` binaries in gated tests so the hand-rolled FAT12 image is proven real, not just self-consistent.

**Tech Stack:** Python 3.12 stdlib (`struct`, `re`, `io`) + new dep **pycdlib** (ISO). System `mtools` (`mdir`/`mcopy`) and `isoinfo` used only in *gated* cross-check tests (auto-skip if absent). Builds on nothing in M1 — it's a leaf module M2b will import.

---

## Spec references

Implements the answer-media generation half of **M2** (`PLAN.md` *Answer Media* + *Stack and Implementation Notes*):

> A slot is specialized on first boot by answer media — a small generated disk mounted into the VM… One or more files, each a `(path/filename, content)` pair… A mount format: floppy (`.img`, FAT, ~1.44 MB) or ISO (read-only)… `{{...}}` placeholders substituted per slot… pure-Python generation — `pycdlib` for ISO, a pure-Python FAT12 writer for floppy. No system tools, no installs.

Substitution variables (initial set, `PLAN.md`): `{{hostname}}`, `{{mac}}`, `{{slot}}`, `{{index}}`, `{{project}}`, `{{golden}}`.

### Design decisions baked into this plan

- **Content is opaque text.** `render()` only replaces *known* `{{var}}` placeholders; an unknown `{{foo}}` is left literal (never errors — the content may legitimately contain braces). Rendered text is encoded **UTF-8**, bytes preserved otherwise (no line-ending munging — the operator controls the content).
- **8.3 filenames only (M2a).** The FAT12 writer requires 8.3-compatible names (`sysprep.inf`, `cmdlines.txt`, `winnt.sif` all qualify). Long-filename (VFAT LFN) support is deferred. The ISO writer keeps the real name via Joliet.
- **Deterministic output.** Fixed volume id / timestamps (no `Date.now`) so identical input → identical bytes (clean tests, reproducible media).
- **Every format has a reader.** `read_floppy`/`read_iso_file` make round-trip the primary test, and the gated `mtools`/`isoinfo` tests give an *independent* second opinion that the images are real.

## File Structure (M2a)

| File | Responsibility |
|------|----------------|
| `junior_sysadmin/answer_media.py` | substitution + FAT12 floppy build/read + ISO build/read + `build_media` dispatch + `AnswerMediaError` |
| `pyproject.toml` | add `pycdlib` dep |
| `tests/test_answer_media_*.py` | substitution / floppy / iso / dispatch unit tests + gated mtools/isoinfo cross-checks |

---

## Task 1: Substitution rendering

`{{var}}` substitution over opaque text content, leaving unknown placeholders literal.

**Files:**
- Create: `junior_sysadmin/answer_media.py`
- Test: `tests/test_answer_media_render.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_answer_media_render.py
from junior_sysadmin.answer_media import (
    SUBSTITUTION_VARS,
    render,
    render_files,
)


def test_render_replaces_known_vars():
    out = render("host={{hostname}} mac={{mac}}",
                 {"hostname": "WS01", "mac": "52:54:0c:22:00:01"})
    assert out == "host=WS01 mac=52:54:0c:22:00:01"


def test_render_tolerates_inner_whitespace():
    assert render("{{ hostname }}", {"hostname": "WS01"}) == "WS01"


def test_render_leaves_unknown_placeholder_literal():
    assert render("{{nope}} {{hostname}}", {"hostname": "WS01"}) == "{{nope}} WS01"


def test_render_stringifies_nonstring_values():
    assert render("i={{index}}", {"index": 7}) == "i=7"


def test_render_files_applies_and_encodes_utf8():
    files = [{"name": "sysprep.inf", "content": "ComputerName={{hostname}}"}]
    out = render_files(files, {"hostname": "WS01"})
    assert out == [("sysprep.inf", b"ComputerName=WS01")]


def test_substitution_vars_documented_set():
    assert set(SUBSTITUTION_VARS) == {
        "hostname", "mac", "slot", "index", "project", "golden"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_answer_media_render.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'junior_sysadmin.answer_media'`

- [ ] **Step 3: Write minimal implementation**

```python
# junior_sysadmin/answer_media.py
"""Answer-media generation: turn a definition (files + mount format +
{{placeholders}}) into a mountable image (FAT12 floppy or ISO).

OS-agnostic and pure-Python: content is opaque text, substitution fills only
known {{vars}} (unknown ones stay literal). The floppy writer is hand-rolled
(no system tools); ISO uses pycdlib. Output is deterministic.
"""

from __future__ import annotations

import re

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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_answer_media_render.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/answer_media.py tests/test_answer_media_render.py
git commit -m "feat: answer-media {{substitution}} rendering

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: FAT12 floppy writer + reader

A hand-rolled 1.44 MB FAT12 image writer (boot sector + 2 FATs + root dir + data) with 8.3 filenames, plus a reader for round-trip verification.

**Files:**
- Modify: `junior_sysadmin/answer_media.py`
- Test: `tests/test_answer_media_floppy.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_answer_media_floppy.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_answer_media_floppy.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_floppy'`

- [ ] **Step 3: Append the FAT12 writer/reader to `junior_sysadmin/answer_media.py`**

Add `import struct` to the top imports (next to `import re`), then append:

```python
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
    if not base or len(base) > 8 or len(ext) > 3:
        raise AnswerMediaError(f"filename {name!r} is not 8.3 compatible")
    try:
        return base.ljust(8).encode("ascii"), ext.ljust(3).encode("ascii")
    except UnicodeEncodeError:
        raise AnswerMediaError(f"filename {name!r} is not ASCII")


def build_floppy(files: list[tuple[str, bytes]],
                 volume_label: str = "ANSWER") -> bytes:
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_answer_media_floppy.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add junior_sysadmin/answer_media.py tests/test_answer_media_floppy.py
git commit -m "feat: pure-Python FAT12 floppy writer + reader (8.3 names)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: ISO writer + reader (pycdlib)

ISO9660 + Joliet image (real filenames preserved via Joliet), via `pycdlib`.

**Files:**
- Modify: `junior_sysadmin/answer_media.py`, `pyproject.toml`
- Test: `tests/test_answer_media_iso.py`

- [ ] **Step 1: Add the dep (CONTROLLER ACTION)**

Add `pycdlib>=1.12` to `pyproject.toml` `[project].dependencies`. Install it into the venv:

Run: `.venv/bin/pip install "pycdlib>=1.12"`
Verify: `.venv/bin/python -c "import pycdlib; print('ok')"` → `ok`

- [ ] **Step 2: Write the failing test**

```python
# tests/test_answer_media_iso.py
from junior_sysadmin.answer_media import build_iso, read_iso_file


def test_iso_roundtrip_via_joliet():
    img = build_iso([("sysprep.inf", b"ComputerName=WS01\r\n"),
                     ("cmdlines.txt", b"[Commands]\r\n")])
    assert img[:5] != b""                       # non-empty image
    assert read_iso_file(img, "/sysprep.inf") == b"ComputerName=WS01\r\n"
    assert read_iso_file(img, "/cmdlines.txt") == b"[Commands]\r\n"


def test_iso_has_iso9660_magic():
    # "CD001" appears in the Primary Volume Descriptor (sector 16, offset 1).
    img = build_iso([("sysprep.inf", b"x")])
    assert b"CD001" in img[:40000]
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_answer_media_iso.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_iso'`

- [ ] **Step 4: Append the ISO writer/reader to `junior_sysadmin/answer_media.py`**

Add to the top imports: `from io import BytesIO` (and keep `import pycdlib` local to the functions to avoid a hard import at module load — see below). Then append:

```python
# ── ISO 9660 + Joliet ───────────────────────────────────────────────
def build_iso(files: list[tuple[str, bytes]], volume_id: str = "ANSWER") -> bytes:
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=3, joliet=3, vol_ident=volume_id)
    try:
        for name, content in files:
            iso_path = "/" + name.upper() + ";1"         # ISO9660 identifier
            iso.add_fp(BytesIO(content), len(content), iso_path,
                       joliet_path="/" + name)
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
```

(Keep `import pycdlib` inside the functions so importing `answer_media` for substitution/floppy doesn't require pycdlib at module load.)

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_answer_media_iso.py -v`
Expected: PASS (2 passed). If `add_fp` rejects the `iso_path` identifier, the cause is the ISO9660 name rules — `name.upper()` of an 8.3-style name (`SYSPREP.INF`) plus `;1` is valid at `interchange_level=3`; do not work around it by dropping Joliet.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/answer_media.py pyproject.toml tests/test_answer_media_iso.py
git commit -m "feat: ISO answer-media writer/reader via pycdlib (Joliet)

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: `build_media` dispatch + filename helper

The public entry point M2b will call: render + build the chosen format; plus the canonical built-media filename per format.

**Files:**
- Modify: `junior_sysadmin/answer_media.py`
- Test: `tests/test_answer_media_dispatch.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_answer_media_dispatch.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_answer_media_dispatch.py -v`
Expected: FAIL — `ImportError: cannot import name 'build_media'`

- [ ] **Step 3: Append to `junior_sysadmin/answer_media.py`**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_answer_media_dispatch.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add junior_sysadmin/answer_media.py tests/test_answer_media_dispatch.py
git commit -m "feat: build_media dispatch + media_filename

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: Gated independent format cross-checks (mtools / isoinfo)

Prove the hand-rolled FAT12 image and the ISO are *real* — readable by independent system tools, not just our own readers. Auto-skips when the tools are absent.

**Files:**
- Create: `tests/test_answer_media_external.py`

- [ ] **Step 1: Write the gated tests**

```python
# tests/test_answer_media_external.py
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
    # mdir lists the file
    listing = subprocess.run(["mdir", "-i", str(img), "::"],
                             capture_output=True, text=True, check=True).stdout
    assert "SYSPREP" in listing and "INF" in listing
    # mcopy extracts identical bytes
    out = subprocess.run(["mcopy", "-i", str(img), "::SYSPREP.INF", "-"],
                         capture_output=True, check=True).stdout
    assert out == b"ComputerName=WS01\r\n"


@pytest.mark.skipif(not _HAVE_ISOINFO, reason="isoinfo not installed")
def test_iso_readable_by_isoinfo(tmp_path):
    iso = tmp_path / "answer.iso"
    iso.write_bytes(build_iso([("sysprep.inf", b"ComputerName=WS01\r\n")]))
    # Joliet extract to stdout
    out = subprocess.run(["isoinfo", "-i", str(iso), "-J", "-x", "/sysprep.inf"],
                         capture_output=True, check=True).stdout
    assert out == b"ComputerName=WS01\r\n"
```

- [ ] **Step 2: Run the gated tests (mtools + isoinfo are installed here)**

Run: `.venv/bin/python -m pytest tests/test_answer_media_external.py -v`
Expected: PASS (2 passed). If a tool is absent on some host: skipped. If `mcopy`/`isoinfo` *reject* our image, that's a real bug in the writer — fix the writer, do not weaken the test. (Note: `mdir`/`mcopy` may print an "is unable to read the boot sector" or codepage notice on stderr but still succeed; rely on the extracted bytes / exit code, not stderr.)

- [ ] **Step 3: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 4: Commit**

```bash
git add tests/test_answer_media_external.py
git commit -m "test: gated mtools/isoinfo cross-checks for generated answer media

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Final verification

- [ ] **Run the full suite (incl. gated external cross-checks)**

Run: `.venv/bin/python -m pytest -v`
Expected: all pass (M0 + M1 + new answer-media unit tests + 2 external cross-checks).

- [ ] **Confirm clean tree**

Run: `git status`
Expected: working tree clean.

---

## Self-Review (spec coverage)

| Requirement (PLAN.md *Answer Media*) | Task(s) |
|--------------------------------------|---------|
| `(filename, content)` file sets | Task 1 (`render_files`), used by all builders |
| `{{...}}` substitution, documented var set | Task 1 |
| Floppy (`.img`, FAT, ~1.44 MB), pure-Python, no system tools | Task 2 |
| ISO (read-only), pycdlib | Task 3 |
| OS-agnostic, opaque/unvalidated content | Task 1 (unknown placeholders literal; no format parsing) |
| `build_media` per chosen mount format | Task 4 |
| Built-media filenames (`answer.img` / `answer.iso`) | Task 4 (`media_filename`) |
| Images are real/mountable | Task 5 (mtools/isoinfo independent reads) |

**Deferred (to M2b or later):**
- The `AnswerMedia`/`Slot` *models*, the golden template → slot artifact copy, per-slot substitution *values*, and mounting the media into a VM → **M2b**.
- VFAT long-filename (LFN) support (M2a requires 8.3); binary (non-text) payloads — both deferred.
- Wiring `build_media` into deploy → **M2b**.
