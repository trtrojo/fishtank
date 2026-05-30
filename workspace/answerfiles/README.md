# Windows XP Unattended Install Floppy

Builds a 1.44 MB FAT12 floppy image containing a `winnt.sif` answer file
that drives an unattended Windows XP setup.

## Files

- `winnt.sif` — sample answer file. Edit before building.
- `build-floppy.sh` — packages the `.sif` into a floppy image.
- `winnt-sif.img` — generated output (1,474,560 bytes).

## Prerequisites

```
sudo apt install dosfstools mtools
```

## Build

```
./build-floppy.sh                       # uses ./winnt.sif → ./winnt-sif.img
./build-floppy.sh path/to/my.sif        # custom answer file
./build-floppy.sh my.sif out.img        # custom answer file + output path
```

The script creates a zero-filled 2880-sector image, formats it FAT12 with
volume label `WINXPUNATT`, and copies the answer file to `A:\winnt.sif`.

## Using the image

Attach the image as a virtual floppy (drive A:) to the VM and boot the
Windows XP install CD. XP setup automatically scans A: for `winnt.sif`
during text-mode setup — no extra boot flag is needed when the file is at
the root of the floppy. If invoking setup from a running OS, use:

```
winnt32 /unattend:a:\winnt.sif
```

QEMU example:

```
qemu-system-i386 \
    -cdrom winxp.iso \
    -fda winnt-sif.img \
    -hda winxp.qcow2 \
    -boot d -m 512
```

VirtualBox: VM Settings → Storage → Floppy Controller → attach
`winnt-sif.img`.

## Editing `winnt.sif`

Before a real install, replace at minimum:

| Field | Section | Notes |
|---|---|---|
| `ProductKey` | `[UserData]` | 25-char XP key |
| `AdminPassword` | `[GuiUnattended]` | `*` means blank; set to a real password to set one |
| `ComputerName` | `[UserData]` | NetBIOS name, ≤15 chars |
| `TimeZone` | `[GuiUnattended]` | Index from Microsoft's TimeZone table (85 = UTC) |
| `JoinWorkgroup` | `[Identification]` | Or swap for `JoinDomain`+credentials |

Setup Manager (`deploy.cab` → `setupmgr.exe` on the XP CD) is the GUI
editor Microsoft ships for these files if you want to regenerate from
scratch.

## Inspect a built image

```
mdir -i winnt-sif.img ::/
mtype -i winnt-sif.img ::/winnt.sif
```

## Troubleshooting

- **Setup ignores the file**: confirm it is named exactly `winnt.sif` and
  lives at the root of A:, not in a subdirectory.
- **Setup pauses for input anyway**: a required key is missing from the
  section that prompted. Check `setupact.log` / `setuperr.log` in
  `%windir%` on the target after the failed run.
- **`mcopy` warns about cluster count**: harmless on loopback images; the
  script sets `MTOOLS_SKIP_CHECK=1` to silence it.
