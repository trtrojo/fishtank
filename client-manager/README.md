# Client Manager

A small FastAPI service for running a fleet of QEMU VMs from declarative YAML.
Pairs with [remote-multiplexer](../remote-multiplexer/) — this service spawns
and controls the VMs, the multiplexer fronts their VNC ports for browser
viewing.

## What it does

- Declarative `vms.yaml`: each VM names a *golden* qcow2 backing image, an
  optional per-VM *seed* (sysprep floppy for XP / cloud-init ISO for modern
  hosts), a network mode, a VNC bind, and hardware sizing.
- Per-VM admin actions: **start**, **stop**, **restart**, **reload from
  golden**. Reload nukes the qcow2 overlay and rebuilds it against the named
  golden version — the fast "VM is trashed, recover" path.
- Ad-hoc CD-ROM mount/eject at runtime via QMP (no VM restart needed).
- Live admin panel showing per-VM status, golden version + newer-version
  hints, the exact `qemu-system-x86_64` command that will be used, and config
  drift detection if you edited the YAML after starting a VM.
- Service restart / config reload never touches running VMs — VMs are
  daemonized at spawn and survive the manager process exiting.

## What it does **not** do

- Build goldens. A golden is a `qcow2` produced externally (manual install +
  sysprep / cloud-init generalize), dropped at
  `<paths.goldens>/<name>/v<N>.qcow2`.
- Build seeds. Per-host identity files (sysprep `.inf` floppies, cloud-init
  ISOs) are produced externally.
- Create network bridges. `network.mode: tap` requires the bridge to already
  exist on the host — the manager refuses to create one, to avoid
  accidentally bridging a malware-infected VM to your LAN.
- Install VMs from ISO. Reload always restores from a frozen golden; if you
  want a fresh install, build a new golden version externally and bump.

## Requirements

- Python 3.10+
- `qemu-system-x86_64`, `qemu-img` on `$PATH`
- A user that can spawn QEMU and (for `network.mode: tap`) attach to the
  configured bridge

## Install

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Quick start

1. Build a generic golden once (out of scope here):
   ```
   /var/lib/cm/goldens/winxp/v1.qcow2
   ```
2. Build a per-VM seed for each office host (out of scope here):
   ```
   /var/lib/cm/seeds/accounting1.img      # FAT12 floppy with sysprep.inf
   ```
3. Copy and edit the example config:
   ```bash
   cp config.example.yaml config.yaml
   $EDITOR config.yaml
   ```
4. Run:
   ```bash
   ./run_manager.py
   ```
5. Open the admin panel at the URL printed on startup
   (default `http://127.0.0.1:8765/`).

## Workflow

**Add a new host (`sales3`):**
1. Produce `/var/lib/cm/seeds/sales3.iso` (or `.img` for XP) externally.
2. Append a stanza to `config.yaml`.
3. Click **Reload config** in the admin panel.
4. `sales3` appears as `stopped`. Click **Start**.

**Reset a wrecked VM:**
- Click **Reload** on its row. The VM is stopped, its qcow2 overlay is
  removed and recreated against the declared golden version, the VM is
  started. ~5 seconds.

**Bump a host to a newer golden:**
1. Drop the new qcow2 at `goldens/<name>/v<N+1>.qcow2`.
2. Bump `golden.version` in the VM's stanza.
3. **Reload config**, then **Reload** the VM.

**Mount a tools ISO at runtime:**
- Open the VM's detail panel, pick from the **Ad-hoc CD-ROM** dropdown, click
  **Apply**. The CD swap is live; no VM restart.

## Config

See `config.example.yaml` for the full schema. Key points:

- `network` is mandatory and explicit per VM. No default — you have to pick
  `none`, `user`, or `tap` and configure it.
- `seed.type` is `floppy` for XP/2000/2003-era sysprep, `cdrom` for modern
  Windows autounattend and cloud-init NoCloud.
- `cdrom:` is an optional default ad-hoc CD-ROM mounted at every start.
  Runtime mounts via the API override it until the next start.
- The `qmp_socket`, `pidfile`, and `overlay_path` for each VM are derived
  from `paths.run` / `paths.overlays` and the VM's `name`; not user-configurable.
- `extra_args:` is an optional per-VM list of strings appended verbatim to the
  QEMU argv. Use it for flags not exposed by the schema (`-soundhw`,
  `-device usb-host`, custom `-machine` options, etc.). The manager doesn't
  validate the contents — if you pass garbage, QEMU will refuse to start and
  the error appears in the start stream. The rendered command in the admin
  panel always reflects whatever's in `extra_args`, so it stays a single
  source of truth.

## On-disk layout

```
<paths.goldens>/
  winxp/v1.qcow2                 # frozen, never modified
  win10-sysprepped/v3.qcow2
<paths.overlays>/
  accounting1.qcow2              # tiny; nuked + recreated on reload
  sales1.qcow2
<paths.seeds>/
  accounting1.img                # sysprep floppy
  sales1.iso                     # cloud-init / autounattend
<paths.isos>/
  winxp-tools.iso                # ad-hoc; browsable in the UI
  drivers.iso
<paths.run>/
  accounting1.pid
  accounting1.qmp                # unix socket
  sales1.pid
  sales1.qmp
```

## API

| Verb   | Path                                  | Notes |
|--------|---------------------------------------|-------|
| GET    | `/api/vms`                            | List with live status |
| GET    | `/api/vms/{name}`                     | Detail |
| GET    | `/api/vms/{name}/qemu-command`        | Argv + rendered shell command |
| POST   | `/api/vms/{name}/start`               | NDJSON stream of phase events |
| POST   | `/api/vms/{name}/stop`                | NDJSON stream |
| POST   | `/api/vms/{name}/restart`             | NDJSON stream |
| POST   | `/api/vms/{name}/reload`              | NDJSON stream (destructive — overlay rebuilt) |
| GET    | `/api/vms/{name}/cdrom`               | Currently-mounted ad-hoc ISO |
| POST   | `/api/vms/{name}/cdrom`               | `{ "iso": "name.iso" }` mount |
| DELETE | `/api/vms/{name}/cdrom`               | Eject |
| GET    | `/api/isos`                           | List ISOs in `paths.isos` |
| GET    | `/api/goldens`                        | `{name: [v1, v2, ...]}` |
| POST   | `/api/reload-config`                  | Re-read YAML; returns added/removed/drifted/orphans |

Lifecycle endpoints stream NDJSON events of the form
`{"phase": "stop", "detail": "system_powerdown"}`, with periodic
`{"event": "heartbeat", "ts": "..."}` and a terminal
`{"phase": "done", "status": "running"}` or `{"phase": "error", "message": "..."}`.

## Events log

A single file at `events_log:` from config — append-only, one JSON object per
line — records every lifecycle action and its outcome. Useful for auditing
malware-handling VMs after the fact:

```
{"ts": "2026-05-23T13:01:14+00:00", "vm": "accounting1", "op": "reload", "event": "begin"}
{"ts": "2026-05-23T13:01:19+00:00", "vm": "accounting1", "op": "reload", "event": "done"}
```

## Security notes

This service is intended for a single trusted operator on a host with QEMU
locally. It has no authentication on the API and binds to localhost by
default — front it with the multiplexer (or any reverse proxy with auth) if
you want it accessible elsewhere. Per-VM network isolation is your
responsibility via the host's bridge / firewall configuration; this service
will not touch host networking.
