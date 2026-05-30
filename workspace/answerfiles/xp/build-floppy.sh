#!/usr/bin/env bash
# Build a 1.44MB FAT12 floppy image containing winnt.sif for Windows XP
# unattended setup. During text-mode setup, XP looks for A:\winnt.sif when
# the floppy is present (and setup was started with winnt /unattend or via
# the F6/unattended path on the install media).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIF="${1:-${SCRIPT_DIR}/winnt.sif}"
OUT="${2:-${SCRIPT_DIR}/winnt-sif.img}"

if [[ ! -f "$SIF" ]]; then
    echo "error: answer file not found: $SIF" >&2
    exit 1
fi

for cmd in mkfs.vfat mcopy; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "error: '$cmd' not found (install dosfstools and mtools)" >&2
        exit 1
    fi
done

# 1.44MB floppy = 1440 KiB = 2880 sectors of 512 bytes
dd if=/dev/zero of="$OUT" bs=512 count=2880 status=none

# -F 12 = FAT12, -n label, standard floppy geometry
mkfs.vfat -F 12 -n "WINXPUNATT" "$OUT" >/dev/null

# Copy the answer file to the root of the image. MTOOLS_SKIP_CHECK avoids
# warnings about non-standard cluster counts on the loopback image.
MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$SIF" ::/winnt.sif

echo "wrote $OUT ($(stat -c%s "$OUT") bytes)"
MTOOLS_SKIP_CHECK=1 mdir -i "$OUT" ::/
