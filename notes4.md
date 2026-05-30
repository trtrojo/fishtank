# Seed floppy fix — sysprep.inf

## Problem

After minting the winxp golden and starting a VM (e.g. `sales1`), the guest
boots into the interactive "Welcome to the Windows XP Setup Wizard" prompt
instead of running mini-setup unattended.

Cause: each per-VM seed floppy ships with `A:\winnt.sif`. But the golden
disk was sysprep'd with `-mini`, so on first boot Windows runs **mini-setup**,
which only looks for an answer file at:

- `A:\sysprep.inf`
- `A:\sysprep\sysprep.inf`
- `C:\sysprep\sysprep.inf`

Mini-setup ignores `winnt.sif` entirely → no answers found → wizard goes
interactive.

## Fix (per-seed, manual)

Replace `winnt.sif` on the floppy with `sysprep.inf` (same content, modulo
i386-only options mini-setup ignores). Already done for `sales1`:

```bash
cd /home/trojo/fishtank/workspace/answerfiles/xp/seeds
MTOOLS_SKIP_CHECK=1 mdel  -i sales1.img ::/winnt.sif
MTOOLS_SKIP_CHECK=1 mcopy -i sales1.img /tmp/sales1-sysprep.inf ::/sysprep.inf
```

Confirmed via `mdir` that the only file on the floppy is now `sysprep.inf`.

## Sysprep.inf vs winnt.sif content differences

i386-setup-only sections/keys that mini-setup ignores (safe to drop):

- `[Data]` block entirely (`AutoPartition`, `MsDosInitiated`,
  `UnattendedInstall`, `floppyless`).
- `[Unattended]` keys: `TargetPath`, `FileSystem=LeaveAlone`, `Repartition=Yes`.

Keys to ADD for clean mini-setup:

- `[Unattended] UnattendSwitch=Yes` — skips any residual welcome/OOBE pages.

Everything else (`[GuiUnattended]`, `[UserData]`, `[Identification]`,
`[Networking]`, `[RegionalSettings]`, `[Display]`, `[Components]`,
`[Shell]`, `[TerminalServices]`) carries over verbatim.

## Open follow-up

`make-seeds.sh` (in `workspace/answerfiles/xp/`) currently writes `winnt.sif`
onto every seed floppy. To fix all 19 XP clients at once:

1. Update `make-seeds.sh` to write `sysprep.inf` instead of `winnt.sif`,
   and to strip the i386-only sections.
2. Update the per-VM `*.sif` source files (or have the script rewrite them)
   to match sysprep.inf conventions.
3. Re-run `make-seeds.sh` to regenerate all `*.img` floppies.
4. Reload affected VMs from the golden (so they re-run mini-setup with the
   new floppy).

The `winnt.sif` for the golden install itself (in
`workspace/answerfiles/xp/golden/`) is unchanged — that one IS the i386
setup answer file and stays as `winnt.sif`.
