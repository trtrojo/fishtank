# Junior Sysadmin

A local, web-based manager for building and running **isolated Windows VM labs** on top of QEMU/KVM — for malware analysis, security testing, and reproducible Windows environments.

Junior Sysadmin is a trusted local tool. It binds to `127.0.0.1` only and has no multi-user authentication: it assumes the operator owns the host. A "lab" is a self-contained, relocatable directory that owns one isolated network, its golden images, slots, management VMs, and full event history.

> The design lives in [`PLAN.md`](PLAN.md). This README is the operator-facing overview.

---

## Core concepts

A lab is built from four nouns. Only golden images and slots have opinionated lifecycles; projects and "running" state are deliberately derived, not stored.

- **Project (the lab)** — a self-contained, portable directory with one isolated inner network (QEMU socket/mcast), its goldens, slots, management VMs, and `events.jsonl` history.
- **Golden image** — a generalized, immutable master disk. Built once from an install ISO, then sealed read-only. The base that slots are filled from.
- **Slot** — a durable, named place that owns a Windows *identity* (hostname, MAC, answer file, optional static IP). A disposable disk (an overlay on the slot's bound golden) drops into it; the slot persists, the disk is throwaway. The generalized golden is **specialized per slot on first boot** via that slot's answer media — so identical overlays never collide on the wire.
- **Management VM** — a traditional persistent "pet" VM (domain controller, jump box, router, mirror, tooling). It has a persistent disk, an optional external NAT NIC for internet/routing, and an offline snapshot tree.

### How state works

"Running" is **never stored** — it is reconciled from the host: a VM is running only if its PID is alive and the process's command line carries the lab's ownership marker. The manifest (`lab.json`) is the source of truth and is written atomically; the SQLite index is a rebuildable cache. All qcow2 backing references are **relative**, so a lab directory can be moved without breaking disk chains.

---

## Requirements

- **Python 3.12+**
- **QEMU 8.x** on the host: `qemu-system-x86_64` and `qemu-img` (KVM acceleration if available; falls back to TCG)
- Python dependencies (installed via the package): `fastapi`, `uvicorn`, `pillow`, `websockets`, `pycdlib`

The in-browser console uses a **vendored VNC multiplexer** (no external VNC client needed): one upstream RFB connection per VM, fanned out to many browser viewers as JPEG-over-WebSocket.

---

## Quick start

```bash
# from the repo root
python -m venv .venv && . .venv/bin/activate
pip install -e .

# launch (defaults shown)
python -m junior_sysadmin
# -> serving on http://127.0.0.1:8765
```

Then open **http://127.0.0.1:8765** and create a project.

### Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `JR_WORKSPACE` | `workspace` | Root directory holding all project/lab folders |
| `JR_DB` | `data/index.db` | SQLite index path (rebuildable cache) |
| `JR_HOST` | `127.0.0.1` | Bind address (loopback only by design) |
| `JR_PORT` | `8765` | HTTP port |

All configuration is host-specific and is never written into a lab, keeping labs portable.

### Frontend (the "Mission Control" UI)

The UI is a React + TypeScript app (Vite) in `web/`. Its production build is committed to
`junior_sysadmin/static/`, so **starting the app needs no Node toolchain** — only rebuilding
the UI does. Node 18+ and `pnpm` are required for building/developing.

**Start the app** — serves the committed UI build:

    python -m junior_sysadmin          # -> http://127.0.0.1:8765

**Build the UI** — regenerate the committed bundle after changing anything under `web/`, then
commit the result:

    cd web
    pnpm install                       # first time only
    pnpm run build                     # type-checks, then outputs to ../junior_sysadmin/static

**Develop the UI** — Vite dev server with hot reload, proxying the API to the running backend:

    cd web
    pnpm run dev                       # -> http://127.0.0.1:5173 (proxies /api to :8765)

Run `python -m junior_sysadmin` in a second terminal while developing. Tests: `cd web && pnpm test`.

---

## Web app features

The single-page UI is organized into panels, each backed by a REST API.

### Projects
Create and select projects. Selecting a project loads its goldens, slots, management VMs, control panel, and events.

### Goldens
Build immutable master images end to end:
- Create a **draft** golden from an install ISO and disk size.
- **Start** the builder VM and drive the Windows installer live in the in-browser console.
- **Finalize/seal** the disk to a read-only master once the install is done.
- **Clone** a sealed golden to iterate, and **delete** goldens you no longer need.

### Slots
Durable, resettable Windows identities:
- Create a slot with a name + hostname, bound to a golden (a deterministic MAC and answer media are generated for it).
- **Deploy** drops a fresh overlay disk (+ answer media) into the slot; **start/stop** boots it (the golden specializes on first boot).
- **Reset** discards the overlay and re-deploys a clean one — the slot identity survives.
- **Undeploy/delete** to free the slot. The durable identity persists; only the disk is disposable.

### Management VMs
Persistent "pet" VMs on the lab's isolated network:
- Create with an optional install ISO, disk size, and an optional **Internet (NAT)** external NIC so the VM can act as a router/gateway for the inner segment.
- **Start/stop/edit/delete** and open the **console**; the persistent disk is never deleted by stop.
- **Snapshot tree** (offline, disk-only) inline under each VM:
  - **Snapshot** freezes the current disk into a read-only node and starts a fresh writable overlay.
  - **Restore** rewinds the active disk onto any snapshot, **branching** the tree (other branches are preserved).
  - **Protect** (🔒) pins a snapshot against deletion; **Delete** removes leaf snapshots only (never one another disk depends on).
  - The current active's parent is marked **●**.

### Control panel
A live grid of every VM in the project (goldens, slots, management VMs):
- Per-VM **screenshot thumbnails** and a **focus console**.
- **Multi-select bulk power**: Start, Shutdown, Reboot, **Ctrl+Alt+Del**, and **Force off**.

### Console
A full in-browser console for any VM, served by the vendored VNC multiplexer:
- Live **video** stream (JPEG-over-WebSocket) with **keyboard and mouse** input.
- **Screenshot** and **video/input** REST endpoints.
- Multiple viewers per VM and multiple VM consoles per page.

### Events
A per-lab audit log (`events.jsonl`, indexed in SQLite) of every operation — create/seal/deploy/start/stop/snapshot/restore/delete — with severity, affected artifacts, and timestamps.

---

## Project layout

```
junior_sysadmin/
  app.py            FastAPI app + all HTTP routes
  config.py         env-driven host configuration
  projects.py       project (lab) CRUD
  goldens.py        golden build/seal/clone lifecycle
  slots.py          slot identity + overlay deploy/reset
  management.py     management VMs + snapshot tree
  answer_media.py   FAT12 floppy + ISO answer-file generation
  power.py          QMP/process power channel (shutdown/reboot/pause/resume/off/cad)
  console.py        VNC console router (screenshot/video/input/ws) per kind
  vnc/              vendored VNC client + JPEG multiplexer
  sessions.py       run-files, reconciliation, VNC display allocation
  runtime.py        the Runtime port: qemu-img/qemu-system/QMP (+ pure argv builder)
  manifest.py       lab.json atomic read/write
  index.py          rebuildable SQLite index
  network.py        deterministic per-lab MAC/mcast parameters
  static/           Mission Control React UI (committed production build)
docs/superpowers/plans/   the milestone implementation plans (M0–M4b)
tests/              pytest suite (unit + gated real-QEMU smoke tests)
```

The **Runtime port** (`runtime.py`) is the single seam between domain logic and external processes. Tests run against an in-memory `FakeRuntime`; a handful of **gated** tests exercise real QEMU and skip automatically when `qemu`/`qemu-img` are absent.

---

## Development & testing

```bash
pip install -e '.[dev]'
python -m pytest -q          # full suite (real-QEMU tests run if qemu is installed)
```

The suite covers the domain services, HTTP routes, answer-media generation, console routing, and reconciliation, plus gated real-QEMU smoke tests (disk/seal/launch/QMP/reconcile, dual-NIC management VMs, and the snapshot overlay chain).

---

## Status & scope

The v1 build roadmap (M0 Foundation → M1 Goldens → M2 Slots → M3 Control panel → M4 Management VMs + snapshots) is complete.

Deliberately deferred past v1 (see `PLAN.md` → *Deferred Capability Gaps*): in-guest agent/automation, sample/artifact transfer, inner-network packet capture, lab export/import packaging, live/RAM snapshots, tap-bridge external NICs, and a turnkey DHCP/router preset.

**Security note:** Junior Sysadmin is a single-operator local tool with no authentication and is intended only for loopback use on a trusted host. Labs are designed to run hostile Windows workloads on an isolated inner network; do not expose the service or bridge lab networks to untrusted hosts.
