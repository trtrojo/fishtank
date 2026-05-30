#!/usr/bin/env bash
# Build the 1.44MB FAT12 floppy used to mint the winxp golden.
#
# Floppy contents:
#   /winnt.sif       — XP unattended setup answer + [GuiRunOnce] that syspreps
#   /sysprep.exe     — extracted from ../deploy.cab
#   /setupcl.exe     — extracted from ../deploy.cab
#
# The full deploy.cab won't fit on a 1.44MB floppy (it's ~1.65MB) so we strip
# it down to just the two binaries the [GuiRunOnce] step needs.
#
# Output: ./winnt-sif.img — the path config.yaml's
# `goldens[name=winxp].install.answer.path` points at.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIF="${1:-${SCRIPT_DIR}/winnt.sif}"
OUT="${2:-${SCRIPT_DIR}/winnt-sif.img}"
CAB="${SCRIPT_DIR}/../deploy.cab"

if [[ ! -f "$SIF" ]]; then
    echo "error: answer file not found: $SIF" >&2
    exit 1
fi
if [[ ! -f "$CAB" ]]; then
    echo "error: deploy.cab not found: $CAB" >&2
    echo "       drop it next to this script (one dir up): \\SUPPORT\\TOOLS\\DEPLOY.CAB on the XP install CD" >&2
    exit 1
fi

for cmd in mkfs.vfat mcopy cabextract; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "error: '$cmd' not found (install dosfstools, mtools, cabextract)" >&2
        exit 1
    fi
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cabextract --directory="$TMP" --quiet --filter='sysprep.exe' "$CAB"
cabextract --directory="$TMP" --quiet --filter='setupcl.exe' "$CAB"

if [[ ! -f "$TMP/sysprep.exe" || ! -f "$TMP/setupcl.exe" ]]; then
    echo "error: deploy.cab did not yield sysprep.exe + setupcl.exe" >&2
    exit 1
fi

# 1.44MB floppy = 1440 KiB = 2880 sectors of 512 bytes
dd if=/dev/zero of="$OUT" bs=512 count=2880 status=none
mkfs.vfat -F 12 -n "XPGOLDEN" "$OUT" >/dev/null

MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$SIF"               ::/winnt.sif
MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$TMP/sysprep.exe"   ::/sysprep.exe
MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$TMP/setupcl.exe"   ::/setupcl.exe

echo "wrote $OUT ($(stat -c%s "$OUT") bytes)"
MTOOLS_SKIP_CHECK=1 mdir -i "$OUT" ::/
