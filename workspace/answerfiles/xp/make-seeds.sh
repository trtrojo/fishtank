#!/usr/bin/env bash
# Generate per-VM mini-setup answer-file floppies from xp/sysprep.inf.
#
# For each VM listed below, writes:
#   xp/seeds/<vm>.inf   — sysprep.inf with ComputerName substituted
#   xp/seeds/<vm>.img   — 1.44MB FAT12 floppy holding A:\sysprep.inf
#
# The .img files are drop-in replacements for the per-VM seed paths in
# client-manager's config.yaml (vms[].seed.path with type: floppy).
#
# NOTE: the golden BUILD uses xp/golden/winnt.sif (i386-setup format) on a
# separate floppy; this script is only for the per-clone seeds.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATE="${SCRIPT_DIR}/sysprep.inf"
OUT_DIR="${SCRIPT_DIR}/seeds"

# VM name -> NetBIOS ComputerName (≤15 chars, A-Z/0-9/- only)
declare -A VMS=(
    [reception1]=EMC-RECEP01
    [accounting1]=EMC-ACCT01
    [accounting2]=EMC-ACCT02
    [sales1]=EMC-SALES01
    [sales2]=EMC-SALES02
    [hr1]=EMC-HR01
    [engineering1]=EMC-ENG01
    [engineering2]=EMC-ENG02
    [engineering3]=EMC-ENG03
    [executive1]=EMC-EXEC01
    [executive2]=EMC-EXEC02
    [it1]=EMC-IT01
    [it2]=EMC-IT02
    [mining1]=EMC-MINING01
    [mining2]=EMC-MINING02
    [shipping1]=EMC-SHIP01
    [marketing1]=EMC-MKT01
    [legal1]=EMC-LEGAL01
    [legal2]=EMC-LEGAL02
)

[[ -f "$TEMPLATE" ]] || { echo "missing template: $TEMPLATE" >&2; exit 1; }
for cmd in mkfs.vfat mcopy; do
    command -v "$cmd" >/dev/null 2>&1 || {
        echo "error: '$cmd' not found (install dosfstools and mtools)" >&2
        exit 1
    }
done
mkdir -p "$OUT_DIR"

for vm in "${!VMS[@]}"; do
    cn="${VMS[$vm]}"
    inf="${OUT_DIR}/${vm}.inf"
    img="${OUT_DIR}/${vm}.img"

    # Substitute the ComputerName line. Anchored to start-of-line + leading
    # whitespace so we don't accidentally match anything else.
    sed -E "s|^([[:space:]]*ComputerName=).*|\1${cn}|" "$TEMPLATE" > "$inf"

    # 1.44MB floppy = 1440 KiB = 2880 sectors of 512 bytes
    dd if=/dev/zero of="$img" bs=512 count=2880 status=none
    mkfs.vfat -F 12 -n "WINXPUNATT" "$img" >/dev/null
    MTOOLS_SKIP_CHECK=1 mcopy -i "$img" "$inf" ::/sysprep.inf

    printf '  %-14s -> %s (cn=%s)\n' "$vm" "$(basename "$img")" "$cn"
done

echo
echo "wrote ${#VMS[@]} seeds to $OUT_DIR"
ls -la "$OUT_DIR"
