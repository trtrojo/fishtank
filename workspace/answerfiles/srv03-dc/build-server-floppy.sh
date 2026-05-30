#!/usr/bin/env bash
# Build a 1.44MB FAT12 floppy image for Windows Server 2003 unattended
# install. Floppy holds:
#   A:\winnt.sif    — base OS setup (from winnt-server2003.sif)
#   A:\dcpromo.inf  — forest creation, invoked at first logon
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIF="${1:-${SCRIPT_DIR}/winnt-server2003.sif}"
DCPROMO="${2:-${SCRIPT_DIR}/dcpromo.inf}"
OUT="${3:-${SCRIPT_DIR}/server2003-unatt.img}"

for f in "$SIF" "$DCPROMO"; do
    [[ -f "$f" ]] || { echo "error: not found: $f" >&2; exit 1; }
done

for cmd in mkfs.vfat mcopy; do
    command -v "$cmd" >/dev/null 2>&1 || {
        echo "error: '$cmd' not found (install dosfstools and mtools)" >&2
        exit 1
    }
done

dd if=/dev/zero of="$OUT" bs=512 count=2880 status=none
mkfs.vfat -F 12 -n "SRV03UNATT" "$OUT" >/dev/null

# Server setup looks for A:\winnt.sif — rename on copy.
MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$SIF"     ::/winnt.sif
MTOOLS_SKIP_CHECK=1 mcopy -i "$OUT" "$DCPROMO" ::/dcpromo.inf

echo "wrote $OUT ($(stat -c%s "$OUT") bytes)"
MTOOLS_SKIP_CHECK=1 mdir -i "$OUT" ::/
