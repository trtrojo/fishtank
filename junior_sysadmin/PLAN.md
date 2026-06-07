# Junior Sysadmin Plan

`junior_sysadmin` is a local, web-based manager for building and running isolated
Windows VM labs. It is a trusted local tool bound to loopback; there is no
multi-user auth in v1.

> This is the lean rewrite of the concept. The previous, larger design is kept
> for reference in `PLAN.old.md`. Where this document and the old one disagree,
> this one wins.

## Core Concept

A lab is built from four nouns. Only the golden image and the slot have
opinionated lifecycles; projects and runtime are deliberately stateless.

- **Project (the lab)** — a self-contained, portable directory that owns one
  isolated network, golden images, slots, management VMs, and event history.
- **Golden image** — a generalized, immutable master disk. Built once, then
  sealed. The base that slots are filled from.
- **Slot** — a durable, named place in the lab that owns a Windows *identity*
  (hostname, MAC, answer file, optional static IP). A disposable disk (an overlay
  on the slot's bound golden) drops into it. The slot persists; the disk is
  throwaway.
- **Management VM** — a traditional persistent "pet" VM (domain controller, jump
  box, router, mirror, tooling). Has a persistent disk and snapshots.

Why slots instead of "cattle": Windows VMs carry identity baggage (SID,
hostname, domain membership, remembered MACs). You cannot stamp out identical
overlays on one wire — they collide. So the identity lives in the **slot**, and
the disk inside it is what's disposable. A generalized golden is **specialized**
per slot on first boot via that slot's answer file. This gives the
reproducible/resettable property without the identity collisions.

## Entities and Lifecycles

State tables are the source of truth for API validation, UI controls, and tests.
`running` is never a modeled state — see Runtime Model.

### Project (lab)

No lifecycle. A project simply exists. It is a portable directory plus a
`lab.json` manifest that owns everything below it.

### Golden image

`draft → finalizing → ready`

| State | Allowed | → Next |
|-------|---------|--------|
| `draft` | edit settings, boot builder & install via console (reboot freely), finalize (when the builder disk exists and is stopped), delete | `finalizing`, deleted |
| `finalizing` | inspect progress | `ready`, or back to `draft` on failure (temp output cleaned + event) |
| `ready` | spawn/deploy slots, clone-to-rebuild, set hardware defaults, delete (only if no slots are bound) | immutable — stays `ready` |

- `ready` means **generalized** (for Windows, syspreped/generalized at finalize)
  and **immutable**. Its disk is never edited in place.
- To change a `ready` golden: clone-to-rebuild → boot the copy → edit → finalize
  as a *new* golden.
- A golden carries hardware **defaults** (RAM, CPU, display) that slots inherit
  and may override.
- The builder VM's run state lives on the runtime session, not on the golden.

### Slot

Bound to exactly one golden at creation (fixed binding). The golden may still be
`draft` when the slot is defined; **deploy** requires the golden to be `ready`.
Slots may be created empty so a whole lab topology can be laid out before any
disk is built.

A slot's fields split into two groups:

- **Identity (durable; `reset` preserves all of this):** hostname/name, MAC,
  answer file, optional role label, golden binding. (No static IP — addressing is
  via DHCP from a management VM; see Project Networking.)
- **Launch config (overridable, applied on next start, never touches disk or
  identity; effective value = slot override else golden default):**
  - RAM
  - CPU
  - display / console preference
  - CD/ISO: a default mounted at boot **and** hot-swappable while running via QMP
    media-change; sourced from the lab's `isos/` so it stays portable.

| State | Allowed | → Next |
|-------|---------|--------|
| `empty` | edit identity + launch config, deploy (golden must be `ready`), delete | `deployed`, deleted |
| `deployed` | start, stop, hot-swap CD, reset (rebuild overlay from bound golden, keep identity + launch config), undeploy (drop disk), delete | `empty`, deleted |

- **deploy**: create a qcow2 overlay on the bound golden + generate/mount the
  slot's answer-file media. First boot specializes the generalized golden into
  this slot's identity.
- **reset**: discard the overlay, re-overlay from the bound golden, re-mount the
  answer file → first boot re-specializes into the *same* identity.
- The CD hot-swap doubles as a live sample-injection path into otherwise isolated
  VMs (partial answer to deferred Gap 1).

### Management VM

Traditional pet. Persistent disk, behaves like a normal VM.

| State | Allowed | → Next |
|-------|---------|--------|
| `stopped` | start, snapshot, restore snapshot, edit, delete | running (runtime) |
| `running` | open console, stop, hot-swap CD | stopped (runtime) |

- Snapshots are **stopped-only external qcow2** files (visible on disk, travel
  with the portable lab). Live/RAM snapshots are deferred.
- Runtime destroy / stop never deletes the persistent disk.

## Runtime Model

`running` is a **fact reconciled against the host**, not a state you transition
into. On application startup and before any runtime-changing action, Junior
Sysadmin checks recorded runtime against reality:

- PID exists + process exists + command line matches the expected QEMU
  binary/VM + QMP responds → the VM is running.
- PID/QMP recorded but no matching process → runtime files are stale; clean them
  and treat the VM as stopped (with an event).
- QMP socket exists but does not respond → treat as needing inspection/cleanup,
  not running.
- A process whose command line does not match the VM record is not treated as
  owned by Junior Sysadmin.
- Reconciliation never deletes persistent disks, golden qcow2 files, generated
  answer media, or snapshots.

This single mechanism serves golden builders, slot disks, and management VMs, and
is what keeps every lifecycle table short.

## Lab Portability (V1 Design Constraints)

A lab is a self-contained, relocatable directory, like a VMware VM folder. V1
does not ship the export/import workflow (see Deferred Gaps), but v1 storage
obeys these constraints so portability is cheap to add later, not a retrofit.

- **Source of truth**: the lab directory `workspace/projects/<slug>/`. A
  `lab.json` manifest inside it fully describes the project, goldens, slots,
  management VMs, snapshots, and their settings/relationships.
- **Rebuildable index**: any global SQLite index used for cross-lab listing is
  derived from per-lab manifests and is fully rebuildable by scanning lab
  directories. Losing the global DB never loses a lab.
- **Relative paths only**: stored artifact paths are relative to the lab root;
  absolute paths are never persisted as lab data. qcow2 backing references
  (slot overlay → golden, management active → snapshot) are relative or rebased
  on load, so backing chains survive relocation.
- **Host-specific data is never stored as lab data**: qemu binary location, the
  runtime bind interface, allocated host ports, absolute mounts — resolved at
  runtime. (The `network.bind_address` constant in `lab.json` is the loopback
  default that defines the isolated segment; it is portable, not host-derived.
  The actual host interface a server binds to is a runtime concern from config.)
- **Runtime files excluded**: `run/` pid/QMP/VNC/console files are host- and
  process-specific, excluded from the portable set, regenerated/reconciled on
  load.
- **Self-containment**: imported install/answer/CD media is copied into the lab
  directory by default. A referenced (not copied) import makes a lab
  non-portable and is recorded as such.

## Project Networking

Each project owns one isolated inner network. Addressing and egress are
**bring-your-own infrastructure**: the app wires the L2 segment, the operator
provides services via management VMs (like a real physical lab).

- Default: QEMU `socket`/`mcast` networking, bound to `127.0.0.1`, one isolated
  L2 segment per project, no host bridge, no internet egress.
- The mcast address and a MAC prefix are derived deterministically from the
  project slug (portable).
- Every slot and VM attaches to the inner segment with a stable, deterministic
  per-slot MAC (part of its durable identity). MAC is a QEMU device property, not
  guest config.
- **Addressing is via DHCP**, served by an operator-built management VM. The app
  does no IPAM, slots do not carry static IPs, and answer files do not configure
  networking.
- **Internet access requires a management VM acting as a router/gateway**: it
  adds one external NIC (NAT/user, or tap to an *existing* host bridge — never
  auto-created) and routes for the inner segment. Slots never get a direct
  external NIC. External NICs are visibly labeled as crossing the lab boundary.
- Consequence: a freshly created lab has L2 connectivity but **no IP service
  until the operator deploys a DHCP/router management VM**. Making that
  DHCP/DNS/router role a first-class preset is deferred (Gap 3 / in-lab services).

## Answer Media

A slot is specialized on first boot by **answer media** — a small generated disk
mounted into the VM. The design is deliberately **OS-agnostic**: junior_sysadmin
treats answer content as opaque text and never parses Windows formats, so it
works for XP/2003 sysprep and anything later without code changes.

An answer-media definition is:

- **One or more files**, each a `(path/filename, content)` pair — e.g.
  `sysprep.inf` plus `cmdlines.txt` and scripts. The operator sets each filename,
  because Windows looks for specific names in specific places.
- A **mount format**, chosen per definition: **floppy** (`.img`, FAT, ~1.44 MB
  cap, classic XP/2003 sysprep) or **ISO** (read-only, no size cap, room for
  scripts).
- **`{{...}}` placeholders** in any file's content, substituted per slot.

Template vs. artifact:

- The **golden** may hold an optional **template** (the file set + filenames +
  default mount format, with placeholders). A convenience seed; it knows the OS,
  so its format matches.
- The **slot owns the real artifact**: a per-slot editable copy of that file set.
  Placeholders are filled from slot fields, and the operator can further
  hand-edit per slot (e.g. DC vs. workstation). `reset` preserves it.
- On deploy, junior_sysadmin renders the files, builds the floppy/ISO, and mounts
  it for first boot.

Substitution variables (initial set): `{{hostname}}`, `{{mac}}`, `{{slot}}`,
`{{index}}`, `{{project}}`, `{{golden}}`.

Notes:

- Content is **opaque and unvalidated** — a bad answer file surfaces at guest
  boot, not in the UI. That is the price of OS-agnosticism.
- Answer media is a **separate device** from the slot's launch-config CD
  (samples); a slot can mount both.
- Source files and built media live in the slot directory and travel with the
  portable lab.

## Golden Build Flow

Building a golden produces a generalized, immutable master disk. The operator
does the Windows-side work; the app handles disk creation, the builder VM, and
sealing.

1. **Create (`draft`)** — operator sets name, install ISO, disk size, hardware
   (RAM/CPU/display), and an optional answer-media template. App creates a blank
   builder disk at `builds/<build_id>/disk.qcow2`. Device defaults target
   XP/2003 compatibility (IDE disk, rtl8139 NIC, std VGA), overridable via extra
   QEMU args.
2. **Boot builder** — a transient runtime session over the builder disk: install
   ISO as CD, embedded VNC console, PID/QMP in `run/`. Running/stopped is
   reconciled, not a golden state. The console can be disconnected and
   reconnected; the VM keeps running.
   - **Build-time networking** (off by default — isolated): the operator may
     attach a NAT/user NIC (internet, for updates/drivers/tools) and/or the
     project inner network (e.g. to reach a mirror management VM). Build-time
     only; not part of the finished golden.
3. **Install & configure** — operator installs Windows, tools, and drivers via
   the console and reboots freely. The golden stays `draft`.
4. **Generalize (operator, in the guest)** — operator runs
   `sysprep /generalize /oobe /shutdown` inside Windows. The app cannot run or
   verify this; it is what lets each slot's answer media specialize the image on
   first boot.
5. **Finalize (app seals)** — gated on the builder being stopped and an operator
   confirmation that the image is sysprepped/generalized (recommended command
   shown in the UI). `draft → finalizing`: app runs `qemu-img convert` of the
   builder disk → `goldens/<name>.qcow2` (compact, immutable) → `ready`. No
   compression by default (the golden backs many overlays).
   - On success, the **builder disk is deleted** — the sealed golden is the
     artifact, and future edits use clone-to-rebuild from it.
   - On failure, the golden returns to `draft`, partial output is cleaned, the
     **builder disk is preserved** for retry, and an event is recorded.

Controls during a build: stop builder (graceful, then force), reconnect console,
delete the draft golden (removes the builder disk).

**Clone-to-rebuild**: to change a `ready` golden, copy its sealed disk into a new
`draft` builder, boot it (mini-setup runs), make changes, re-sysprep, and
finalize as a new golden. The original golden is untouched.

## Management VM Snapshots

Stopped-only external qcow2 snapshot chains. Live/RAM snapshots and chain
merge/rebase are deferred. All backing references are **relative**, so the chain
travels with the portable lab. Create, restore, and delete all require the VM to
be stopped.

**Structure**

- The VM boots from `active.qcow2`, an overlay at the leaf of a chain.
- Snapshots are frozen ancestor disks under `management/<vm>/snapshots/<id>.qcow2`.
- Snapshots form a **tree**: each has a parent, and restoring an older snapshot
  then continuing creates a branch. This is the honest qcow2 model (VMware-like);
  linear-only was rejected because it would force destroying snapshots on
  restore.

**Create**

- Freeze the current `active.qcow2` → register it as `snapshots/<id>.qcow2`.
- Create a fresh `active.qcow2` backed (relative) by that snapshot.
- Record: label (e.g. `clean-install`), description, disk path, parent, created.

**Restore**

- Preserve the selected snapshot unchanged.
- **Discard the current working `active.qcow2`** (a confirmation warns that
  changes since the last snapshot are lost; the operator can snapshot first to
  keep them).
- Create a fresh `active.qcow2` backed by the selected snapshot; point the VM's
  active disk + current parent at it.
- Branches the tree; all existing snapshots are preserved.

**Delete**

- Allowed **only for a snapshot with no dependents** — nothing is backed by it
  and it does not back the current active (leaves-only). Otherwise delete-blocked,
  showing the blockers.
- Removes the file + record. No commit/rebase (deferred).

Restore and delete are destructive/confirmed actions, naming affected and
preserved artifacts.

## Console and Display

Console access reuses the **remote-multiplexer** pattern: a built-in VNC
multiplexer serves the browser, fanning out one upstream connection per VM to
many viewers, with multiple VMs visible on one page.

**Backend**

- The `vnc_proxy` module from remote-multiplexer is **vendored** (copied) into
  junior_sysadmin and adapted: a pure-Python RFB 3.8 `VNCClient` per session with
  a shared, versioned framebuffer; a WebSocket facade; and the browser-side
  `VNCViewer`. Frames are sent as **JPEG over WebSocket**, not raw RFB.
- The server adopts **FastAPI + uvicorn + websockets** for the WS fan-out
  (replacing the stdlib HTTP server in the disposable prototype).

**Sessions**

- Each running VM (slot, management VM, or golden builder) exposes a QEMU VNC
  port on loopback (`-vnc 127.0.0.1:<display>`).
- On VM start, junior_sysadmin opens a multiplexer **session keyed by VM id**
  against that loopback port — dynamic/ad-hoc, not YAML — and tears it down on
  stop, runtime destroy, or stale-runtime reconciliation.
- Sessions are **pure runtime**: never in `lab.json`; VNC ports are host-specific
  (excluded from the portable set), allocated per VM at start and checked free
  immediately before QEMU launch. No free port → start is blocked with an event.

**Fan-out**

- **N viewers per VM**: many browser clients attach to one VM's session and all
  receive the same broadcast frames from its single upstream connection.
- **Multiple VMs per page**: the dashboard embeds one `VNCViewer` per VM tile, so
  several live consoles render at once.
- **Input is free-for-all** (last-writer-wins) — fits v1's trusted local single
  operator. A one-controller / N-viewer lock is a later option.

**Programmatic control**

The same vendored backend exposes a per-VM control API (also from
remote-multiplexer), kept in v1:

- **Capture**: fetch a still **screenshot** (JPEG/PNG) and an **MJPEG video
  stream** for any session.
- **Input injection**: submit **key**, **mouse** move/click, and **type-string**
  events to any session via the API.
- This enables scripted screen automation (screenshot → click → type) at the RFB
  layer with **no guest agent required**. It partially covers the deferred
  remote-guest-management gap (Gap 1) at the screen/input level; an in-guest agent
  remains the path for command execution and file collection.

## Lab Control Panel (UI)

The operator's main view: a command-and-control panel over the project's VMs,
built on the console multiplexer (input/capture) and the QMP power channel.

**Layout**

- A **grid/wall** of all VMs in the project (slots, management VMs, and any
  golden builder), each tile showing a live console, name, and status.
- **Focus a tile** for full-size keyboard/mouse control plus a control bar.
- **Scale**: unfocused tiles render cheap periodic **screenshots**; only the
  focused VM uses the full **WebSocket stream**, so a wall of many VMs is not many
  full video feeds.

**Two control channels**

- **Input (VNC)** — keyboard, mouse, and key macros, including a dedicated
  **Ctrl+Alt+Del** button (sent via the `send-key` path, since the browser would
  otherwise intercept it).
- **Power (QMP)** — start (app launch), graceful shutdown (`system_powerdown`),
  reset / hard reboot (`system_reset`), force off (`quit` / terminate the owned
  process), and optional pause/resume (`stop` / `cont`).

**Multi-VM control**

- **Multi-select for bulk power**: start / stop / reset / force-off /
  Ctrl+Alt+Del across the selected VMs at once.
- **Input stays single-focus**: keyboard/mouse only ever reach the one focused
  VM. Broadcast input is deliberately out of v1 (too easy to type into the wrong
  machines); a control-lock / broadcast mode is a later option.

Power actions follow the runtime and recovery rules: they act only on the
verified owned QEMU process, never delete persistent disks, emit events, and the
destructive ones (force off, reset) confirm first.

## Recovery and Events (lean)

The point of recovery is one promise: **a crash or a failed operation never loses
or corrupts real data** — golden disks, snapshots, answer media, and management
VM disks. Worst case there is some temp junk to clean up and the operator
retries. This is kept deliberately lighter than the old plan's formal taxonomy.

Five primitives:

1. **Reconciliation** (see Runtime Model) — on startup and before any runtime op,
   verify recorded runtime against the host (PID + QMP + command-line match). A
   stale record (recorded running, no matching process) → clean `run/` files,
   mark the VM stopped, emit an event. Never touches persistent disks, goldens,
   answer media, or snapshots.
2. **Atomic disk ops** — every disk-affecting op (finalize, deploy, reset,
   snapshot create/restore/delete, import) runs minimal preflight (paths inside
   the lab, inputs exist, enough free space, lifecycle allows it, no conflicting
   op on the same target), writes to a **new/temp path, then swaps the pointer**.
   A failure leaves the prior last-known-good artifact intact, plus a partial to
   clean.
3. **Concurrency** — one runtime-changing op per VM and one disk-affecting op per
   target (golden/slot/VM/snapshot chain) at a time; conflicts are blocked with a
   message.
4. **Events** — an append-only log; every destructive, long-running, failed, or
   reconciling op emits one. A failed op's event names the next action (retry /
   inspect / clean up / restore) as a UI affordance, not a formal state.
5. **Confirmations** — destructive/boundary ops confirm first, naming affected
   and preserved artifacts (delete, slot reset, golden finalize, snapshot
   restore/delete, external NIC).

Event fields: `id`, `correlation_id`, `timestamp`, `severity`, `actor`,
`target` (type + id), `operation`, `status`, `message`, `affected_artifacts`,
`preserved_artifacts`, `remediation`. Queryable by project / target / severity /
time; retained indefinitely; the UI paginates.

Cut from the old plan: the named 6-outcome failure taxonomy, the 6-verb recovery
vocabulary as a formal contract, the per-operation artifact-safety matrix, and
per-failure entity states.

## Deferred Capability Gaps

Required by a practical malware-analysis lab but intentionally deferred from v1.
Documented so scope and host-safety implications are decided, not discovered.
Each crosses the guest boundary at runtime and carries live malware, so the
host-safety model matters as much as the feature.

**None of these are started before a working v1 beta exists** — they are
revisited post-beta. Some may be satisfied by integrating existing commercial or
third-party tools rather than building them in-house.

### Gap 1: Remote guest management & automation

- **Need**: drive guests programmatically — push a sample, run commands, collect
  output/artifacts, orchestrate a detonate → observe → collect loop — without
  manual console clicking. The embedded VNC console is human-only.
- **Candidate approaches**: prefer integrating an existing commercial or
  third-party remote-management / orchestration product over building and
  maintaining custom in-guest code. Build-it-ourselves fallback: a lightweight
  agent baked into the golden, communicating over a `virtio-serial` channel or
  the inner network; one-shot tasks via the slot answer file / startup scripts;
  an orchestration API that issues jobs and reads results over that channel.
  (qemu-guest-agent exists but is unreliable on XP/2003.)
- **Why deferred**: requires an agent in the golden (touches build/finalize and
  the trust model), a command/result transport, and a strict boundary — this is
  literally remote code execution into VMs running malware, and the results
  channel must never let hostile output execute or escape on the host.
- **Would touch**: golden build flow (agent install), a guest-comms transport,
  data model for jobs/results, events, and a "host never auto-executes guest
  output" safety rule.

### Gap 2: Sample / artifact transfer

- **Need**: get files in and out of running VMs. First-boot answer media and the
  per-slot CD (read-only, at-boot + hot-swap) partially cover "in"; there is no
  clean "out" path and no read-write share.
- **Candidate approaches**: a per-slot host drop directory via `virtio-9p`/
  virtfs (needs a guest driver XP lacks natively), a per-slot writable scratch
  disk, runtime-generated ISOs via CD hot-swap (already possible for "in"), or
  transfer through a management VM file share on the inner network.
- **Why deferred**: needs a host-path safety model (where drops live, size
  limits, read-only vs read-write), and the "out" direction carries live malware
  to the host, so it needs quarantine handling. 9p needs guest support XP lacks.
- **Would touch**: artifact safety + import boundaries, QMP device attach, a
  transfer/quarantine workspace dir, data model + events, and a hostile-file
  handling rule.

### Gap 3: Inner-network packet capture

- **Need**: capture traffic on the isolated segment; the console shows the
  screen, not the wire. Traffic analysis is often the whole point of the lab.
- **Candidate approaches**: per-NIC capture via QEMU `-object filter-dump`
  writing pcap into the lab, toggled per slot/VM start; or a capture/tooling
  management VM (Zeek/Wireshark) bridged onto the inner network.
- **Why deferred**: pcaps grow unbounded and hold live hostile traffic, so they
  need retention/size/storage and handling policy; `filter-dump` also changes
  the QEMU argv contract v1 keeps minimal.
- **Would touch**: QEMU net/process generation (capture flag per NIC), a
  `captures/` directory, data model + events for capture state, and
  retention/performance rules.

### Also deferred (condensed)

- **In-lab network services** — DHCP/DNS/gateway/fake-internet on the isolated
  segment; buildable today as a management VM.
- **Lab export/import** — VMware-style package/transfer/register; v1 honors the
  Lab Portability constraints so this stays a packaging feature, not a data-model
  rewrite.
- Per-slot network *topology* editing beyond identity, host bridge creation,
  live/RAM snapshots, snapshot chain merge/rebase, multi-user auth, guest
  desktop-resolution automation, live memory hotplug/resize.

## Manifest Schema (`lab.json`)

One manifest per lab, at the lab root, holding all durable definitions. It is the
**source of truth**; a global SQLite index is derived from it (and from each
lab's events) purely for cross-lab listing and fast queries, and is fully
rebuildable by scanning `workspace/projects/*/lab.json`. Losing the global index
loses nothing.

Rules:

- **Stable opaque string IDs** (e.g. `gld_01`, not sequential ints) so a future
  import cannot collide.
- **All paths lab-relative**; **no host-specific data** (no qemu binary, no
  workspace path, no host ports) — those resolve at runtime.
- **`schema_version`** at the top for future migration.
- **Answer-media content is inline text** (matches the paste-in-a-textbox UX);
  the floppy/ISO is rebuilt from it on deploy. V1 answer media is text files
  only; binary payloads are deferred.

Shape:

```json
{
  "schema_version": 1,
  "project": {
    "name": "Corp Lab", "slug": "corp-lab",
    "network": { "mode": "socket-mcast", "mcast_address": "239.12.34.56",
                 "bind_address": "127.0.0.1", "mac_prefix": "52:54:0c:22" },
    "created_at": "2026-06-06T12:00:00Z"
  },
  "goldens": [{
    "id": "gld_01", "name": "winxp_corp", "slug": "winxp-corp",
    "state": "ready", "generalized": true,
    "disk": "goldens/winxp-corp.qcow2",
    "hardware": { "ram_mb": 512, "cpu": 1, "display": "1024x768" },
    "qemu": { "nic_model": "rtl8139", "disk_bus": "ide", "extra_args": [] },
    "answer_template": {
      "mount_format": "floppy",
      "files": [{ "name": "sysprep.inf", "content": "[Unattended]\n..." }]
    },
    "builder": null
  }],
  "slots": [{
    "id": "slt_01", "name": "ws01", "hostname": "WS01",
    "golden_id": "gld_01", "state": "deployed",
    "identity": {
      "mac": "52:54:0c:22:00:01", "role": null,
      "answer_media": {
        "mount_format": "floppy",
        "files": [{ "name": "sysprep.inf", "content": "ComputerName=WS01\n..." }]
      }
    },
    "launch_config": { "ram_mb": 1024, "cpu": null, "display": null, "cd": "isos/tools.iso" },
    "deploy": { "overlay": "slots/ws01/overlay.qcow2",
                "answer_built": "slots/ws01/answer.img", "first_boot_done": false }
  }],
  "management_vms": [{
    "id": "mvm_01", "name": "dc01", "state": "stopped",
    "active_disk": "management/dc01/active.qcow2", "current_parent": "snp_01",
    "hardware": { "ram_mb": 2048, "cpu": 2, "display": "1024x768" },
    "qemu": { "nic_model": "rtl8139", "disk_bus": "ide", "extra_args": [] },
    "inner_nic_mac": "52:54:0c:22:80:01", "external_nic": null,
    "snapshots": [{
      "id": "snp_01", "label": "clean-install", "description": "",
      "disk": "management/dc01/snapshots/snp_01.qcow2", "parent": null,
      "protected": false, "created_at": "..."
    }]
  }]
}
```

Field notes:

- `launch_config` values are `null` to mean "inherit golden default" — that is
  the override resolution.
- Snapshots nest under their VM and form a tree via `parent` + the VM's
  `current_parent`.
- `builder` is `null` except while a golden is `draft` (then it carries
  `build_id`, builder disk path, install ISO, and build-time NIC toggles).
- `external_nic` is `null`, `{ "mode": "user" }`, or `{ "mode": "tap",
  "bridge": "<name>" }`.

### Events

Events live in a per-lab append-only `events.jsonl` (one JSON object per line) in
the lab root, so audit history travels with the portable lab. The global SQLite
index ingests them for querying by project / target / severity / time; it is
rebuilt from `events.jsonl` files.

Consequence for **project deletion**: removing a project deletes its directory
and its `events.jsonl` with it (deleting the folder is the delete). The
`project.delete` event recorded in the index is therefore a within-session
convenience only — it has no surviving source and is dropped on the next index
rebuild. Durable cross-lab lifecycle auditing (a workspace-level log surviving
deletion) is deferred past M0.

### Artifact layout (paths relative to the lab root)

- `lab.json` — portable manifest, source of truth
- `events.jsonl` — portable append-only event log
- `goldens/<golden>.qcow2`
- `builds/<build_id>/disk.qcow2`
- `slots/<slot>/overlay.qcow2` (relative backing → golden)
- `slots/<slot>/answer.img` or `answer.iso` (built answer media; rebuilt from the
  inline manifest content)
- `management/<vm>/active.qcow2` (relative backing → snapshot)
- `management/<vm>/snapshots/<snapshot-id>.qcow2`
- `isos/` — copied install/CD media (portable)
- `run/*.pid`, `run/*.qmp` — host-specific runtime files (excluded from portable
  set; regenerated/reconciled on load)

## Design Decisions (resolved)

All six open mechanics are now settled:

- **Project networking** — isolated socket/mcast L2, deterministic per-slot MAC,
  DHCP/egress via operator-built management VMs, no app IPAM (see Project
  Networking).
- **Answer media** — OS-agnostic opaque file-set + floppy/ISO + `{{substitution}}`,
  golden template optional, slot owns the artifact (see Answer Media).
- **Golden build flow** — draft builder → operator install + sysprep/generalize →
  app finalize (qemu-img convert/seal); optional build-time NAT/inner-net; builder
  disk deleted on success (see Golden Build Flow).
- **Management VM snapshots** — stopped-only external qcow2 tree, relative
  backing, restore discards current active (confirmed), leaves-only delete (see
  Management VM Snapshots).
- **Recovery + events** — lean model: reconciliation + atomic temp-then-swap disk
  ops + per-target concurrency + append-only events + confirmations; formal
  taxonomy cut (see Recovery and Events).
- **Manifest schema** — `lab.json` source of truth (opaque ids, relative paths,
  inline answer text), per-lab `events.jsonl`, rebuildable global index (see
  Manifest Schema).
- **Console and display** — vendored VNC multiplexer (FastAPI + JPEG-over-WS),
  one upstream per VM fanned out to N viewers, multiple VMs per page, plus a
  per-VM screenshot/video/input API; free-for-all input (see Console and
  Display).
- **Lab control panel** — grid of VM tiles (screenshots for unfocused, WS stream
  for focused), VNC input + Ctrl+Alt+Del, QMP power (start/shutdown/reset/force
  off/pause), bulk power on multi-select, single-focus input (see Lab Control
  Panel).

## Stack and Implementation Notes

Decided before build; defaults unless revised.

- **Language/runtime**: Python 3.12.
- **Server**: FastAPI + uvicorn + websockets (needed for the console WS fan-out).
- **Frontend**: vanilla JS / HTML / CSS, no build step — matches the vendored
  `VNCViewer`.
- **Storage**: `lab.json` + `events.jsonl` per lab (source of truth); a global
  SQLite index via raw `sqlite3` (no ORM), rebuildable from labs.
- **Console**: vendored `vnc_proxy` (from remote-multiplexer); deps include
  Pillow (framebuffer → JPEG) and websockets. Proxy auth disabled — v1 is
  loopback-only, no auth.
- **Answer media**: pure-Python generation — `pycdlib` for ISO, a pure-Python
  FAT12 writer for floppy. No system tools, no installs.
- **Runtime port**: one abstraction wrapping `qemu-img`, `qemu-system`, QMP, and
  PID handling, so domain logic is unit-testable against a mock Runtime.
- **Tests**: pytest — unit tests for pure logic (manifest, slug, MAC/port
  allocation, QEMU-arg generation, snapshot-chain rules, answer-media render) and
  flows against the mock Runtime.
- **Host prereqs**: `qemu-system-x86_64`, `qemu-img`, and the Python deps above.

## Build Roadmap

Incremental milestones; M0 → M1 is the smallest slice that proves the
architecture end to end.

- **M0 — Foundation**: FastAPI skeleton; `lab.json` read/write + relative-path
  resolution; SQLite index + rebuild; `events.jsonl`; project CRUD. No QEMU.
- **M1 — Golden build**: blank disk → boot builder VM → live console via the
  vendored multiplexer → finalize/seal. First real QEMU, console, and runtime
  reconciliation.
- **M2 — Slots**: answer-media generation → deploy (overlay + media) → boot →
  first-boot specialization → reset.
- **M3 — Control panel**: grid view, multi-viewer, QMP power actions,
  Ctrl+Alt+Del, bulk power on multi-select.
- **M4 — Management VMs + snapshots**: pet VMs + stopped-only external qcow2
  snapshot tree.

Reconciliation and the lean recovery rules are threaded through from M1 onward.

## Assumptions

- V1 is a trusted local tool bound to `127.0.0.1`.
- Host has `qemu-system-x86_64` and `qemu-img`.
- Targets are Windows VMs (XP / Server 2003 era first), specialized per slot via
  answer files; the golden is a generalized master.
- QEMU socket/mcast networking is acceptable for the isolated inner network.
- Bridge/tap mode requires existing host networking and never creates host
  bridges.
- A lab is a self-contained, relocatable directory; export/import packaging is
  deferred but the storage constraints are honored in v1.
- Management VM snapshots are stopped-only external qcow2 chains in v1.
- Console uses a vendored VNC multiplexer (FastAPI + WebSocket, JPEG frames):
  multiple viewers per VM, multiple VMs per page, plus a screenshot/video/input
  API. The host has the proxy's Python dependencies available.
