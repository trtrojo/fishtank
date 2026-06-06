# Junior Sysadmin Plan

## Summary

`junior_sysadmin` is a local web-based VM manager for building and running an isolated malware-lab style environment.

The core model has three parts:

- **Projects** own the workspace, isolated inner-VM network, golden profiles, cattle batches, management VMs, and event history.
- **Golden Profiles** are finalized master VM profiles: qcow2 disk plus the settings needed to spawn disposable cattle.
- **Cattle VMs** are disposable qcow2 overlays backed by a Golden Profile.
- **Management VMs** are custom persistent pet VMs used for management servers, tooling, jump hosts, domain services, package mirrors, routers, or similar infrastructure.

Example:

- Golden profile: `winxp_corp`
- Cattle: `winxp_corp_01`, `winxp_corp_02`
- Management VM: `mgmt01`

## Plan Hardening Scope

This section captures the operational points and future potentials that must be
settled before implementation starts. It does not expand v1 scope; it makes the
current scope testable and recoverable.

Handled points:

- Lifecycle states and allowed transitions for every stateful resource.
- Partial-failure behavior for disk, runtime, identity media, import, and
  snapshot operations.
- Local safety boundaries for host paths, imported files, QEMU arguments,
  browser requests, and external NICs.
- VM process, QMP, PID, console, and VNC drift or collision handling.
- Event/audit detail for destructive, failed, cleanup, and lab-boundary actions.
- Storage/import policy for copy/reference behavior, allowed types, size
  checks, duplicate handling, and path traversal prevention.
- Destructive confirmation rules that name affected and preserved artifacts.
- Performance targets and validation methods for common reads and long-running
  operations.
- Deferred potentials that should not accidentally enter v1.

V1 boundaries preserved:

- Cattle remain disposable overlays backed by Golden Profiles.
- Golden Profile artifacts remain immutable after cattle are created.
- Per-cattle network editing is deferred.
- Bridge/tap mode uses existing host networking and never creates host bridges.
- Management VM snapshots are stopped-only external qcow2 chains.
- Live RAM/device-state snapshots and snapshot chain merge/rebase are deferred.
- Multi-user authentication/authorization is deferred; v1 remains trusted local
  loopback.
- Guest OS desktop resolution automation is deferred; v1 manages console/viewer
  preference only.
- Each lab is a self-contained, relocatable directory: metadata and artifacts are
  co-located and use lab-relative paths so a lab can be moved or copied. The
  export/import workflow itself is deferred (see Lab Capability Gaps), but v1
  honors the storage constraints in Lab Portability.

## Failure Taxonomy

All operations must map failures into one of these outcomes:

- **Blocked**: The operation did not start because preflight checks failed. No
  artifacts are changed. The UI shows the blocking reason.
- **Retryable**: The operation stopped before changing durable state or after
  rolling back temporary changes. The operator can retry without cleanup.
- **Recoverable**: The operation changed some durable state but preserved the
  last known-good artifact. The operator can retry, inspect, or restore.
- **Cleanup-needed**: The operation left temporary or orphaned files that are not
  active runtime artifacts. The UI exposes cleanup and records an event.
- **Terminal**: The requested action completed and no automatic retry is
  expected.
- **Unknown**: Recorded state cannot be trusted until reconciled against process
  state, QMP reachability, and expected files.

## Operator Recovery Actions

Failure and unknown states must expose one clear next action:

- **Retry**: Run the same operation again after transient failure.
- **Inspect**: Show logs, event history, QMP/PID details, and affected paths.
- **Clean up**: Remove temporary or orphaned artifacts that are not preserved.
- **Restore**: Return to a last known-good active disk, snapshot, or builder
  disk when available.
- **Leave unchanged**: Preserve the current artifact and record that no cleanup
  was performed.
- **Explicit delete**: Delete a persistent disk or preserved artifact only after
  a separate destructive confirmation.

## Lifecycle States

State tables are the source of truth for API validation, UI controls, and tests.

### Projects

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `active` | create profile, create management VM, view events, update project network when no VMs are running | delete workspace in v1 | `archived` if added later | inspect |
| `blocked` | inspect, view events | create runtime artifacts | `active` after issue resolved | retry or inspect |

### Golden Profiles

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `draft` | edit settings, configure identity media, start build, delete profile | spawn cattle | `building`, `deleted` | retry |
| `building` | open console, stop build, inspect events | finalize, spawn cattle, mutate disk settings | `build-stopped`, `build-failed` | inspect |
| `build-stopped` | finalize, restart build, delete build | spawn cattle until finalized | `finalizing`, `building` | retry |
| `finalizing` | inspect progress | edit settings, spawn cattle, delete disk | `finalized`, `finalize-failed` | inspect |
| `finalized` | spawn cattle, update launch-safe defaults, clone/refinalize | disk-affecting edits | `locked` after cattle creation | inspect |
| `locked` | clone/refinalize, update launch-safe defaults | disk-affecting edits, identity-defining edits | `locked` | clone |
| `finalize-failed` | retry finalize, inspect, clean up temp output | spawn cattle | `finalizing`, `build-stopped` | retry or clean up |

### Profile Builds

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `created` | start, delete | finalize | `running`, `deleted` | retry |
| `running` | open console, request graceful stop, runtime destroy | finalize, delete builder disk | `stopping`, `failed`, `stopped` | inspect |
| `stopping` | inspect, force stop after timeout | finalize until stopped | `stopped`, `failed` | force stop |
| `stopped` | finalize, restart, delete | open active console | `finalizing`, `running`, `deleted` | retry |
| `failed` | inspect, retry start, clean up runtime files | finalize until stopped cleanly | `running`, `cleanup-needed` | inspect or clean up |
| `unknown` | reconcile, inspect | start, finalize, delete | `running`, `stopped`, `failed` | reconcile |

### Cattle Batches

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `previewed` | deploy, regenerate preview | start VMs | `deploying` | retry |
| `deploying` | inspect progress | second deploy, delete profile | `deployed`, `partial-failure`, `failed` | inspect |
| `deployed` | start cattle, destroy batch, view generated artifacts | edit backing profile disk | `destroying`, `partial-failure` | inspect |
| `partial-failure` | inspect, retry missing VMs, clean up failed items | start missing VMs | `deployed`, `cleanup-needed` | retry or clean up |
| `destroying` | inspect progress | start VMs, deploy again | `destroyed`, `cleanup-needed` | inspect |
| `destroyed` | view events | start VMs | terminal | inspect |

### Cattle VMs

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `created` | start, runtime destroy, edit launch-safe overrides | per-VM network edit | `starting`, `destroying` | retry |
| `starting` | inspect, open console when ready | second start, reload | `running`, `failed`, `unknown` | inspect |
| `running` | open console, request stop, save next-start launch override | reload, delete overlay directly | `stopping`, `unknown` | inspect |
| `stopping` | inspect, force stop after timeout | start | `stopped`, `failed` | force stop |
| `stopped` | start, reload from golden, runtime destroy, edit launch-safe overrides | per-VM network edit | `starting`, `reloading`, `destroying` | retry |
| `reloading` | inspect progress | start, destroy | `stopped`, `cleanup-needed` | restore or clean up |
| `destroying` | inspect progress | start, reload | `destroyed`, `cleanup-needed` | clean up |
| `destroyed` | view events | start | terminal | inspect |
| `unknown` | reconcile, inspect | start, reload, destroy | `running`, `stopped`, `failed` | reconcile |

### First-Boot Identity Media

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `not-generated` | generate, preview variables | attach | `generated`, `failed` | retry |
| `generated` | attach on first boot, inspect contents | regenerate after first boot without confirmation | `attached`, `failed` | inspect |
| `attached` | mark first boot observed, detach on next boot policy if configured | destructive regenerate | `first-boot-observed`, `unknown` | inspect |
| `first-boot-observed` | preserve, inspect, explicit regenerate for future boot | automatic attach | terminal | leave unchanged |
| `failed` | inspect, retry generate, clean up partial image | attach | `generated`, `cleanup-needed` | retry or clean up |
| `unknown` | inspect, mark observed manually, preserve | automatic delete | `generated`, `first-boot-observed` | inspect |

### Management VMs

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `draft` | edit settings, import/create disk, delete definition | start without active disk | `stopped`, `import-failed` | retry |
| `stopped` | start, edit settings, snapshot, restore snapshot, runtime destroy, explicit disk delete | create live snapshot | `starting`, `snapshotting`, `restoring`, `destroying` | retry |
| `starting` | inspect, open console when ready | second start, snapshot | `running`, `failed`, `unknown` | inspect |
| `running` | open console, request stop, runtime destroy | snapshot, restore snapshot, disk delete | `stopping`, `unknown` | inspect |
| `stopping` | inspect, force stop after timeout | start, snapshot | `stopped`, `failed` | force stop |
| `snapshotting` | inspect progress | start, restore, delete disk | `stopped`, `snapshot-failed` | inspect |
| `restoring` | inspect progress | start, snapshot, delete selected snapshot | `stopped`, `restore-failed` | restore or inspect |
| `destroying` | inspect progress | start | `stopped`, `cleanup-needed` | clean up |
| `unknown` | reconcile, inspect | start, snapshot, restore, delete disk | `running`, `stopped`, `failed` | reconcile |

### Management VM Snapshots

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `available` | restore when VM stopped, delete if no dependents, inspect | restore while VM running | `restoring`, `deleted` | inspect |
| `current-parent` | restore, inspect | delete while active disk depends on it | `available` when new parent selected | inspect |
| `protected` | restore, inspect | delete | `available` if unprotected later | inspect |
| `delete-blocked` | inspect dependents | delete | `available` after dependents removed | inspect |
| `unknown` | inspect chain, reconcile paths | restore, delete | `available`, `delete-blocked` | reconcile |

### Runtime Sessions

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `allocated` | start QEMU, reserve VNC/QMP/PID paths | allocate duplicate ports | `running`, `failed` | retry |
| `running` | QMP commands, console attach, stop | delete runtime files directly | `stopping`, `exited`, `unknown` | inspect |
| `exited` | collect exit status, clean runtime files | send QMP command | `stopped`, `failed` | clean up |
| `stale` | inspect, clean up runtime files after verification | assume running | `stopped`, `unknown` | clean up |
| `unknown` | reconcile PID, QMP, process command line, and expected paths | start another process | `running`, `stale`, `stopped` | reconcile |

### Console Sessions

| State | Allowed Operations | Blocked Operations | Next States | Recovery |
|-------|--------------------|--------------------|-------------|----------|
| `allocated` | open browser console, proxy/connect VNC | allocate same port to another VM | `active`, `failed` | retry |
| `active` | view console, disconnect | delete backing VM disk | `disconnected`, `stale` | inspect |
| `disconnected` | reconnect while VM running, clean session | assume VM stopped | `active`, `released` | retry |
| `stale` | inspect, clean up console files | reconnect without validation | `released`, `active` | clean up |
| `released` | allocate again | reconnect old token/session | terminal | retry |

## Restart and Drift Reconciliation

On application startup and before any runtime-changing operation, Junior
Sysadmin reconciles recorded runtime state against host reality:

- If PID exists, process exists, command line matches expected QEMU binary and
  VM identifiers, and QMP responds, state becomes `running`.
- If PID exists but no process exists, runtime session becomes `stale`; VM state
  becomes `unknown` until runtime files are cleaned or events are inspected.
- If QMP socket exists but does not respond, state becomes `unknown`; controls
  allow inspect and force cleanup, not start.
- If process exists but command line does not match the VM record, it is not
  treated as owned by Junior Sysadmin.
- If recorded state is `running` but no matching process exists, VM state
  becomes `stopped` only after stale runtime files are removed or marked stale.
- Reconciliation emits an event with prior state, observed state, final state,
  affected runtime files, and remediation.
- Reconciliation never deletes persistent disks, Golden Profile qcow2 files,
  generated identity media, or snapshots.

## Artifact Operation Safety

All disk-affecting operations run these preflight checks before changing
durable state:

- Normalize paths and verify they remain inside the configured workspace unless
  the operation explicitly imports a referenced host file.
- Verify required input files exist and are regular files where expected.
- Estimate free space for output artifacts and temporary files.
- Verify resource lifecycle state permits the operation.
- Verify locks: locked Golden Profiles reject disk-affecting edits.
- Verify snapshot dependencies before restore/delete.
- Verify no conflicting runtime operation is active for the same VM, profile,
  batch, or snapshot.
- Create a correlation ID and start event before the first durable change.

Operation safety rules:

| Operation | Atomicity Boundary | Partial Failure State | Preserved Artifacts | Recovery |
|-----------|--------------------|-----------------------|---------------------|----------|
| Golden finalization | Final qcow2 path is registered on the profile | `finalize-failed` | builder disk, prior finalized disk if any | retry finalize or clean temp output |
| Identity media generation | Generated image path is registered to VM/profile | `failed` or `cleanup-needed` | source templates and prior generated image | retry generate or clean partial image |
| Cattle preview | Preview is returned to UI | blocked/retryable only | profile and workspace unchanged | retry preview |
| Cattle deploy | VM record and overlay are both registered for each VM | `partial-failure` | Golden Profile, successful overlays, identity templates | retry missing VMs or clean failed items |
| Cattle runtime destroy | QEMU stopped and overlay deletion started | `cleanup-needed` | Golden Profile, profile settings, project, generated identity media, events | retry destroy or clean runtime files |
| Cattle reload | replacement overlay registered | `cleanup-needed` | Golden Profile and previous state until replacement is active | restore previous overlay if retained or retry |
| Management disk import | active disk path registered | `import-failed` | source import file | retry import or clean partial copy |
| Snapshot create | snapshot disk registered and new active overlay created | `snapshot-failed` | previous active disk | retry snapshot or restore active disk pointer |
| Snapshot restore | new active overlay registered from selected snapshot | `restore-failed` | selected snapshot disk and prior active disk until switch | restore prior active disk or retry |
| Snapshot delete | dependency check passes and snapshot path removal starts | `cleanup-needed` | dependent snapshots and active disk | retry delete or inspect dependents |
| Explicit disk delete | operator confirms exact disk path | terminal or `cleanup-needed` | unrelated VM definition and events | retry delete or leave unchanged |

Batch operations record both per-item and aggregate status. If a cattle deploy
creates overlays for some VMs and fails for others, successful VMs remain
visible, failed items are marked with remediation, and cleanup never removes
successful overlays silently.

## Local Security and Import Boundaries

Junior Sysadmin v1 is a trusted local tool bound to loopback. It is not a
multi-user service, but host-powerful operations still need strict boundaries:

- HTTP service and console access bind to `127.0.0.1` by default.
- Browser requests are same-origin by default. Cross-origin use is rejected
  unless a future feature adds explicit configuration.
- Host paths are normalized before validation. `..`, symlink escapes, and paths
  outside the project workspace are rejected for generated artifacts.
- Imports can copy from user-selected host paths into the project workspace.
  Referenced imports are allowed only when the plan explicitly calls them out
  and records the original absolute path.
- Allowed import types in v1: `.iso`, `.qcow2`, `.qcow`, `.img`, `.flp`,
  `.vfd`, `.xml`, `.inf`, `.sif`, `.txt`, `.cmd`, `.bat`, `.reg`, `.ps1`, and
  `.ini` when used as identity or install media inputs.
- Unsupported file extensions are rejected before copy/registration.
- Imports check source readability, destination free space, duplicate names,
  and destination path collision. Duplicates use a deterministic suffix or are
  rejected with a clear message.
- Invalid imports leave existing records and artifacts unchanged.
- QEMU extra args are stored as structured tokens, not shell strings.
- QEMU args that request host path passthrough, host networking, privilege
  escalation, arbitrary monitor sockets, or device access outside the project
  require explicit confirmation or are rejected in v1.
- Shell interpolation, command separators, and wrapper commands are rejected in
  QEMU binary and extra-arg fields.

## Destructive and Boundary-Crossing Confirmations

The UI must show a confirmation before actions that delete files, replace active
disk pointers, cross the isolated lab boundary, or finalize immutable artifacts.

Each confirmation states:

- Operation name.
- Target resource name and type.
- Affected artifacts.
- Preserved artifacts.
- Whether the action is retryable.
- Whether cleanup may be needed.
- Lab-boundary warning when external NICs are involved.

Actions requiring confirmation:

- Runtime destroy for cattle and management VMs.
- Explicit persistent disk deletion.
- Snapshot restore and snapshot deletion.
- Golden finalization.
- Batch cattle deploy/destroy.
- Bridge/tap external NIC configuration.
- QEMU extra args that alter host access or networking.

## VM Process Management

Start behavior:

- A start request first reconciles existing runtime state.
- If the VM is already `running`, start is blocked and reports the existing
  runtime session.
- If stale runtime files exist, start is blocked until cleanup or reconciliation
  completes.
- Start reserves PID, QMP, and VNC paths before launching QEMU.
- Failed launch records stdout/stderr summary, exit status when available, and
  remediation.

Stop behavior:

- Stop first attempts a graceful ACPI/QMP shutdown.
- If the VM has not stopped within the configured timeout, the UI exposes force
  stop.
- Force stop terminates only the verified owned QEMU process.
- Stop never deletes persistent management VM disks, Golden Profiles, snapshots,
  or generated identity media.

Concurrent operation behavior:

- One runtime-changing operation may run per VM at a time.
- One disk-affecting operation may run per profile, batch, VM, or snapshot chain
  at a time.
- Conflicting requests return a blocked state with the active correlation ID.

Runtime destroy behavior:

- Runtime destroy stops QEMU, cleans verified PID/QMP/console runtime files, and
  then applies VM-type preservation rules.
- Cattle runtime destroy deletes disposable overlays but preserves Golden
  Profiles, project definitions, identity templates, generated identity media,
  and events.
- Management VM runtime destroy preserves the persistent active disk and VM
  definition.

## Console and VNC Handling

- VNC listens on loopback by default.
- VNC ports are allocated from a configured project range and checked for
  availability immediately before QEMU launch.
- If the preferred port is in use, allocation retries within the project range.
- If no port is available, VM start is blocked before launch and records an
  event.
- Console sessions are tied to a VM/runtime correlation ID.
- Browser console access may be proxied by the app or connected directly to a
  loopback endpoint, but the chosen mode is recorded in the VM event stream.
- Console sessions expire when QEMU exits, runtime destroy completes, or stale
  runtime cleanup releases the session.
- Stale console files can be cleaned without deleting persistent disks.

## Event and Audit Model

Events support dashboard status, recovery, and audit review.

Event fields:

- `id`
- `correlation_id`
- `severity`: `info`, `warning`, `error`, `critical`
- `actor`: `local-operator` or `system`
- `target_type`
- `target_id`
- `operation`
- `status`: `started`, `progress`, `succeeded`, `failed`, `blocked`,
  `cleanup-needed`, `reconciled`
- `message`
- `affected_artifacts`
- `preserved_artifacts`
- `remediation`
- `created_at`

Event rules:

- Every destructive or lab-boundary action emits an event.
- Every partial failure emits an event with affected and preserved artifacts.
- Reconciliation emits an event when recorded state changes.
- Long-running operations emit progress or status events.
- Event queries can filter by project, severity, target type/id, operation,
  status, and time range.
- Project dashboards show recent events without scanning disk artifacts.
- V1 retains events indefinitely unless an explicit future retention feature is
  added. The UI may paginate/filter to keep dashboards responsive.

## Performance Targets and Validation

Targets are measured on a typical local project with up to 10 Golden Profiles,
10 active profile builds, 10 cattle batches, 100 cattle VMs, 20 management VMs,
100 snapshots, and 10,000 events.

| Workflow | Target | Measurement |
|----------|--------|-------------|
| Project dashboard visible state | Initial visible data in under 1 second | manual acceptance or automated UI timing |
| VM list rendering | 120 VMs visible/filterable in under 1 second | automated or manual timing |
| Event retrieval | 100 most recent filtered events in under 500 ms | integration timing |
| Cattle preview | 100 generated names/MACs/VNC ports/paths in under 1 second | unit or integration timing |
| Batch deploy | UI shows progress within 1 second and updates at least every 5 seconds | manual acceptance with mocked QEMU/file ops |
| Golden finalization | UI remains responsive and emits progress/status events | manual acceptance |
| Snapshot restore | UI remains responsive and emits progress/status events | manual acceptance |
| Import operations | UI remains responsive and reports copy/register progress | manual acceptance |

Fallback behavior:

- Long-running disk and VM operations run in background work units.
- If a target is exceeded, the UI still shows current status, correlation ID,
  and recent progress event.
- Performance regressions are validated through quickstart checks or automated
  tests once implementation exists.

## Deferred Potentials

These are known future pressures and are intentionally deferred from v1:

- **Per-cattle network editing**: deferred to preserve cattle reproducibility
  and project network isolation.
- **Host bridge creation**: deferred; bridge/tap mode requires existing host
  networking.
- **Live memory/device-state snapshots**: deferred; snapshots are stopped-only
  external qcow2 chains.
- **Snapshot chain merge/rebase**: deferred; v1 preserves visible chain
  artifacts and dependency checks.
- **Multi-user authentication and authorization**: deferred; v1 remains a
  trusted local loopback tool.
- **Guest OS desktop resolution automation**: deferred; v1 stores console/viewer
  preference only.
- **Sample/file transfer for running VMs**: deferred; see Lab Capability Gaps.
  V1 injects files only via first-boot identity media.
- **Inner-network packet capture**: deferred; see Lab Capability Gaps. V1 has no
  pcap tap on the project segment.
- **In-lab network services (DHCP/DNS/gateway/fake-internet)**: deferred; see Lab
  Capability Gaps. V1 provides a dumb isolated L2 segment only.
- **Lab export/import workflow**: deferred; see Lab Capability Gaps. V1 honors the
  Lab Portability storage constraints but does not ship packaging/transfer.

## Lab Capability Gaps (Deferred from v1)

These capabilities are required by a practical malware-analysis lab but are
intentionally deferred from v1. They are documented here so scope, host-safety
implications, and future entry points are decided rather than discovered. Each
gap names the problem, what a real lab needs, candidate approaches, why it is
deferred, and what implementing it would touch.

V1 stance summary:

- V1 ships the disposable-clone-farm model: golden builds, cattle overlays,
  management pets, snapshots, isolated networking, console, and recovery.
- V1 does not ship sample movement, traffic capture, or in-lab services. An
  operator can hand-build the latter two as a management VM today; the entries
  below define how Junior Sysadmin would make them first-class later.

### Gap 1: Sample and Artifact Transfer

- **Problem**: The only file-injection mechanism in v1 is identity media, which
  is first-boot-only. After a cattle or management VM is running there is no
  supported way to move a file in or pull an artifact out except over the inner
  network to a management VM.
- **Why a lab needs it**: Malware analysis is push-sample-in / pull-results-out
  by definition. First-boot-only injection cannot serve a detonate/collect loop.
- **Candidate approaches** (decide later, do not assume one yet):
  - Runtime-attached read-only media: generate an ISO/floppy on demand and
    attach it to a running VM via QMP, mirroring the identity-media generator.
  - Per-VM host drop directory exposed as a virtio-9p/virtfs share, mounted
    inside the guest by a guest helper.
  - A project "transfer" management VM that owns a host-visible share and serves
    the inner network (buildable in v1 with no new code).
- **Why deferred**: Each option crosses the guest boundary at runtime and needs
  a host-path safety model (where drops live, size limits, read-only vs
  read-write, traversal rules) consistent with the import boundaries. 9p/virtfs
  also requires guest-side support that XP/2003 lacks without drivers.
- **Would touch**: artifact-operation safety, local import boundaries, QMP
  device attach in VM process management, a new transfer artifact directory in
  the workspace layout, data-model fields for attached transfer media, events
  for attach/detach, and a destructive/boundary confirmation when a transfer
  channel can write back to the host.

### Gap 2: Inner-Network Packet Capture

- **Problem**: V1 has no way to capture traffic on the project's isolated L2
  segment. Console (VNC) shows the screen, not the wire.
- **Why a lab needs it**: Traffic analysis is frequently the whole point of a
  malware lab; without pcap the isolated network is observable only from inside
  a guest.
- **Candidate approaches** (decide later):
  - Per-VM NIC capture via QEMU `-object filter-dump` (or `-net dump`) writing a
    pcap into the project workspace, toggled per VM start.
  - A project-level capture by routing the inner segment through a tap/hub the
    app can sniff, which conflicts with the no-host-bridge boundary and is the
    weaker option.
  - A capture-and-tooling management VM (Security Onion / Zeek / Wireshark)
    bridged onto the inner segment (buildable in v1).
- **Why deferred**: Capture files grow without bound and contain live malware
  traffic, so they need retention, size, and storage-location policy and a
  clear "this file may contain hostile payloads" handling rule. `filter-dump`
  also changes the QEMU argv contract, which v1 keeps minimal.
- **Would touch**: QEMU network generation and process management (capture flag
  per NIC), workspace layout (a `captures/` directory), data-model fields for
  capture state and file paths, performance/retention rules for large pcaps,
  events for capture start/stop, and a boundary note that captures hold live
  malicious traffic.

### Gap 3: In-Lab Network Services

- **Problem**: socket/mcast gives the project a dumb isolated L2 wire with no
  DHCP, DNS, gateway, or simulated internet. Cattle have no IP until an operator
  hand-builds infrastructure, and the plan currently assumes that silently.
- **Why a lab needs it**: Most guests need addressing and name resolution to
  behave normally, and malware often needs a believable but contained internet
  (INetSim / FakeNet-style) to exhibit behavior without real egress.
- **Candidate approaches** (decide later):
  - A first-class "services" management VM preset that ships/points at a known
    services image (DHCP/DNS/gateway, optional fake-internet) and auto-attaches
    to the inner network.
  - App-managed lightweight services on the inner segment without a full guest,
    which is a much larger build and likely out of scope even for v-next.
  - Documented recipe + preset only: keep services as a management VM but make
    the role first-class in the UI and wizard.
- **Why deferred**: Real fake-internet tooling is its own subsystem, and any
  "gateway" role interacts with the external-NIC lab-boundary rules; getting
  isolation guarantees right is more important than shipping it fast.
- **Would touch**: project networking (a designated services/gateway role on the
  inner segment), management VM workflow and wizard (a services preset and
  role marker), data-model fields for the services role, UI labeling so an
  operator can see which VM provides addressing/egress, and boundary
  confirmations when a services VM also bridges to a real network.

### Gap 4: Lab Export and Import

- **Problem**: There is no first-class way to move a whole lab between hosts the
  way VMware imports a VM/OVF. V1 makes a lab self-contained and relocatable (see
  Lab Portability), but the packaging, transfer, and registration workflow is not
  built.
- **Why a lab needs it**: Operators want to archive a known-good lab, share it,
  or move it to a bigger host, carrying images, configuration, and history
  together as one unit.
- **Candidate approaches** (decide later):
  - Export = package the lab directory (manifest + disks + copied media, minus
    `run/`) into a single archive; import = unpack, validate the manifest, rebase
    backing chains to the new root, detect slug/network collisions, and register.
  - Folder-based: open an existing lab directory in place without archiving,
    relying on the same manifest and rebase logic.
  - A portable bundle format with a version field so future schema changes can be
    migrated on import.
- **Why deferred**: The risky parts (backing-chain rebase, slug/network
  collision handling, manifest schema versioning, and verifying a moved lab is
  internally consistent) need the v1 storage model to be stable and proven first.
  The Lab Portability constraints are honored in v1 precisely so this stays a
  packaging feature rather than a data-model rewrite.
- **Would touch**: a manifest schema/version, the global index rebuild path,
  qcow2 backing rebase in artifact-operation safety, import-boundary and
  free-space checks for incoming archives, collision detection against existing
  labs, events for export/import, and UI for export, import, and conflict
  resolution.

### V1 Workaround Note

Until they are implemented, Gaps 1-3 can be covered manually by creating a
management VM that provides file shares, packet capture, and network services on
the project inner segment. V1 does not automate, label, or safety-check that
workaround; the entries above define the first-class versions. Gap 4 has no
manual workaround in v1 beyond copying the lab directory by hand, which the Lab
Portability constraints make safe to do while the lab is stopped.

## Project Networking

Each project owns one default isolated inner-VM network.

V1 network defaults:

- QEMU socket/mcast networking.
- Bound to `127.0.0.1`.
- No LAN bridge by default.
- No internet egress by default.
- One isolated L2 segment per project.

Cattle networking:

- Cattle always attach to the project inner network.
- Cattle do not expose per-VM network editing in v1.
- Each cattle VM receives a stable unique MAC address.

Management VM networking:

- Management VMs attach to the project inner network by default.
- Management VMs may optionally add one second external NIC.
- External NIC modes:
  - `user` NAT for internet-bound access.
  - `tap` bridge using an existing host bridge.
- Bridge mode must require a bridge name and must not create host bridges automatically.
- External NICs should be visibly labeled in the UI as crossing the isolated lab boundary.

QEMU network generation:

- Inner NIC:
  - `-netdev socket,id=net0,mcast=<project_mcast>,localaddr=127.0.0.1`
  - `-device rtl8139,netdev=net0,mac=<assigned_mac>`
- Optional NAT NIC:
  - `-netdev user,id=net1,...`
  - `-device rtl8139,netdev=net1,mac=<assigned_mac>`
- Optional bridge NIC:
  - `-netdev tap,id=net1,ifname=<tap_name>,script=no,downscript=no`
  - `-device rtl8139,netdev=net1,mac=<assigned_mac>`

## Golden Profile Workflow

A Golden Profile is both a finalized disk and a master VM profile.

Create a profile such as `winxp_corp` through a wizard. The wizard collects:

- Install ISO.
- Disk size.
- RAM and CPU.
- QEMU binary and extra QEMU args.
- VNC/display defaults.
- Identity media configuration.
- Project network is shown as read-only: the profile uses the project inner network.

Build/finalize flow:

- App creates a blank qcow2 builder disk.
- App boots a temporary builder VM.
- UI embeds the builder VM console using the VNC viewer.
- Operator manually installs and configures the OS.
- Operator shuts down the builder VM.
- **Finalize Golden** is enabled only after shutdown.
- Finalize converts/seals the builder disk into the Golden Profile qcow2.
- The full launch profile is stored with the disk.

## Immutability And Refinalizing

Golden Profiles are editable until cattle are created from them.

Once cattle exist:

- The profile is locked.
- The finalized qcow2 is immutable.
- Disk-affecting and identity-defining settings are not changed in place.

Refinalizing means:

- Deep-copy the locked profile into a new editable profile.
- Boot that copy as a maintenance/builder VM.
- Make changes.
- Shut it down.
- Finalize it as a new profile.

This avoids user-facing artifact versioning while preserving reproducibility.

## Launch-Safe Overrides

Some settings can change without changing the golden disk or guest identity. These are **launch-safe overrides**.

V1 launch-safe fields:

- RAM size.
- Console/display preference.
- Optional display adapter choice if exposed later.

Rules:

- Golden Profiles store default launch-safe settings.
- Cattle VMs may store per-VM launch-safe overrides.
- Effective value resolution:
  - Cattle override if present.
  - Otherwise Golden Profile default.
- Overrides do not unlock or mutate the finalized golden qcow2.
- Overrides do not count as refinalizing a golden.
- Overrides do not create a new Golden Profile.
- If changed while a VM is running, the new value is saved and applies on next start.

For v1, display resolution means **console/display preference**, not guaranteed guest OS desktop resolution.

- Store desired viewer/window resolution.
- Use it to size the embedded viewer and future display defaults.
- Do not attempt to change the Windows XP desktop resolution inside the guest in v1.

## Cattle Workflow

Spawn cattle from a Golden Profile.

User chooses:

- Golden Profile.
- Count.
- Name prefix.
- Number padding.
- Optional batch label.
- Optional batch-level launch-safe overrides.

The app previews generated cattle:

- VM names.
- MAC addresses.
- VNC ports.
- Overlay paths.
- Identity media paths.
- Effective RAM/display settings.
- Project inner network.

Deploy creates:

- One qcow2 overlay per VM.
- One runtime VM record per VM.
- Per-VM identity media when configured.
- Stable VNC and MAC assignments.

Cattle inherit all profile settings by default. Future design leaves room to promote a cattle VM into a pet via per-VM overrides, but v1 remains cattle-first.

## Identity Media

Replace fixed "seed strategy" with **Identity Media**.

V1 supports XP/Server 2003 sysprep-style floppy/FAT images first.

V1 workflow:

- Import sysprep or answer files into the Golden Profile.
- Wizard lets the operator choose files to place on generated media.
- Junior Sysadmin creates one image per cattle VM.
- Variables are substituted per VM, starting with:
  - VM name.
  - MAC address.
  - batch index.
  - project/profile name.

Default mount policy:

- Attach identity media on first boot after deploy.
- Track enough state to know whether first boot has happened.

Generic custom-media escape hatch:

- Image type.
- Mount type.
- Volume label.
- Files to include.

Future presets can add:

- Windows autounattend ISO.
- Linux cloud-init NoCloud ISO.
- USB/FAT images.

## Management VM Workflow

Management VMs are persistent custom VMs created through the same VM wizard.

They are intended for:

- Management servers.
- Domain controllers.
- Jump boxes.
- Package mirrors.
- Tooling servers.
- Routers or gateways.

Wizard fields:

- VM name.
- Disk size or existing disk import.
- RAM and CPU.
- Install ISO or existing qcow2 source.
- QEMU binary and extra args.
- Console/display preference.
- Inner project NIC enabled by default.
- Optional second NIC:
  - none.
  - NAT/user.
  - bridge/tap with bridge name.

Management VM disk lifecycle:

- Management VMs use persistent qcow2 disks.
- Each management VM has an active qcow2 disk path.
- If snapshots are used, the active disk is an external qcow2 overlay in a visible snapshot chain.
- Runtime destroy stops QEMU and cleans pid/QMP/console runtime files.
- Runtime destroy does not delete the persistent disk.
- A separate explicit "delete VM disk" action can be added later.

Management VM controls:

- Start.
- Stop.
- Open console.
- Runtime destroy.
- Snapshot.
- Restore snapshot.
- No reload-from-golden action by default.

## Management VM Snapshots

Snapshots are v1 management-VM-only. Cattle continue to use disposable overlays and reload-from-golden.

Use external qcow2 snapshot chains, not qcow2 internal snapshots:

- Snapshot artifacts remain visible on disk.
- Junior Sysadmin can reason about parent/child relationships in SQLite.
- Restores can preserve the selected snapshot artifact by creating a new active overlay from it.

V1 snapshot rules:

- Create snapshot requires the management VM to be stopped.
- Restore snapshot requires the management VM to be stopped.
- Delete snapshot is allowed only when no active disk or newer snapshot depends on it.
- Chain merge/rebase is deferred.
- Live RAM/device-state snapshots are deferred.
- Snapshot names are user-visible labels such as `clean-install` or `before-domain-promo`.

Create snapshot flow:

- Verify the VM is stopped.
- Treat the current active disk as the new snapshot base.
- Move or register that active disk under the VM's `snapshots/` directory.
- Create a fresh active qcow2 overlay backed by the new snapshot disk.
- Record snapshot metadata: name, description, disk path, parent snapshot, created timestamp.

Restore snapshot flow:

- Verify the VM is stopped.
- Preserve the selected snapshot disk unchanged.
- Create a fresh active qcow2 overlay backed by the selected snapshot disk.
- Update the management VM's active disk path and current snapshot parent.
- Record an event showing which snapshot was restored.

## Runtime Destroy

Cattle runtime destroy:

- Stop QEMU.
- Delete overlay disk.
- Delete pid/QMP files.
- Delete ephemeral console session.
- Preserve Golden Profile, golden qcow2, project definitions, identity media templates, generated identity media, and event logs.

Management VM runtime destroy:

- Stop QEMU.
- Delete pid/QMP files.
- Delete ephemeral console session.
- Preserve persistent qcow2 disk and VM definition.

## Lab Portability (V1 Design Constraints)

A lab (one project and everything it owns) must be a self-contained, relocatable
directory, the way a VMware VM folder is. V1 does not ship the export/import
workflow (see Lab Capability Gaps), but v1 storage must obey these constraints so
that portability is cheap to add later instead of a painful retrofit.

Source of truth:

- The lab directory `workspace/projects/<slug>/` is the source of truth for the
  lab. Everything needed to reconstruct the lab on another host lives inside it.
- The lab directory contains a `lab.json` manifest describing the project, golden
  profiles, profile builds, identity-media templates, cattle batches and VMs,
  management VMs, snapshots, and their relationships and settings.
- If a global SQLite index/cache is used for cross-lab listing and queries, it is
  derived from the per-lab manifests and is fully rebuildable by scanning lab
  directories. Losing the global DB never loses a lab.

Path rules:

- All stored artifact paths are relative to the lab directory root. Absolute
  paths are never persisted as lab data.
- The application resolves relative paths against the current lab root at load
  time, so a moved or renamed parent directory does not break the lab.
- qcow2 backing-file references in the chain (cattle overlay -> golden, management
  active disk -> snapshot) use relative backing paths, or are rebased to the
  current lab root on load, so backing chains survive relocation.

Host-specific vs. portable data:

- Host-specific values are resolved from host config at runtime and are never
  stored as lab data: qemu binary location, host bind address, allocated host
  ports, and any absolute host mount points.
- Runtime files (`run/` pid/QMP/VNC sockets, console sessions) are host- and
  process-specific. They are excluded from the portable set and are regenerated
  or reconciled on load (see Restart and Drift Reconciliation), never carried
  between hosts.
- Network identity (mcast address, MAC prefix) is derived deterministically from
  the slug and is portable. On a future import, a slug or network collision with
  an existing lab on the target host must be detected and resolved.

Self-containment rule:

- Imported install/identity media is copied into the lab directory by default so
  the lab does not depend on host files outside it. A referenced (not copied)
  import makes a lab non-portable and is recorded as such.

## Data Model

Core tables:

- `projects`
  - name, slug, workspace path, network mode, mcast address, local bind address, MAC allocation settings.
- `golden_profiles`
  - project id, name, slug, lock state, finalized disk path, hardware defaults, QEMU settings, display defaults, identity-media template id.
- `profile_builds`
  - golden profile id, builder disk path, pid/QMP paths, VNC port, status, timestamps, error.
- `identity_media_templates`
  - profile id, preset type, imported file list, variables, image type, mount policy.
- `cattle_batches`
  - project id, golden profile id, name prefix, count, batch-level launch overrides, status.
- `cattle_vms`
  - batch id, name, backing profile id, overlay path, identity media path, MAC, VNC port, runtime state, first-boot state, launch overrides, future override JSON.
- `management_vms`
  - project id, name, active disk path, hardware settings, QEMU settings, display settings, inner NIC MAC, optional external NIC config, current snapshot parent id, runtime state.
- `management_vm_snapshots`
  - management vm id, name, description, disk path, parent snapshot id, created timestamp, protected flag.
- `events`
  - correlation id, severity, actor, target type/id, project/profile/batch/vm
    references, operation, status, message, affected artifacts, preserved
    artifacts, remediation, timestamp.

Artifact layout (the lab directory is `workspace/projects/<slug>/`; paths below
are relative to that root and form the portable set unless noted):

- `lab.json` (portable manifest; source of truth for the lab)
- `goldens/<profile>.qcow2`
- `builds/<build_id>/disk.qcow2`
- `overlays/<vm>.qcow2` (relative backing reference to the golden)
- `management/<vm>/active.qcow2` (relative backing reference to its snapshot)
- `management/<vm>/snapshots/<snapshot-id>.qcow2`
- `identity/<vm>.img`
- `isos/` (copied install/identity media; copied-in by default for portability)
- `run/*.pid`, `run/*.qmp` (host-specific runtime files; excluded from the
  portable set, regenerated/reconciled on load)

## API Shape

Projects:

- `GET /api/projects`
- `POST /api/projects`
- `GET /api/projects/{project_id}`
- `PATCH /api/projects/{project_id}/network`

Golden profiles:

- `POST /api/projects/{project_id}/profiles`
- `GET /api/projects/{project_id}/profiles`
- `GET /api/profiles/{profile_id}`
- `POST /api/profiles/{profile_id}/clone`
- `PATCH /api/profiles/{profile_id}/launch-defaults`

Golden builds:

- `POST /api/profiles/{profile_id}/build/start`
- `POST /api/profile-builds/{build_id}/stop`
- `POST /api/profile-builds/{build_id}/finalize`
- `DELETE /api/profile-builds/{build_id}`

Identity media:

- `POST /api/profiles/{profile_id}/identity-media`
- `POST /api/identity-media/{template_id}/preview`

Cattle:

- `POST /api/profiles/{profile_id}/cattle/preview`
- `POST /api/profiles/{profile_id}/cattle/deploy`
- `POST /api/batches/{batch_id}/destroy`
- `PATCH /api/vms/{vm_id}/launch-overrides`
- `DELETE /api/vms/{vm_id}/launch-overrides`
- `POST /api/vms/{vm_id}/start`
- `POST /api/vms/{vm_id}/stop`
- `POST /api/vms/{vm_id}/reload`
- `POST /api/vms/{vm_id}/destroy`
- `GET /api/vms/{vm_id}/console`

Management VMs:

- `POST /api/projects/{project_id}/management-vms`
- `GET /api/projects/{project_id}/management-vms`
- `GET /api/management-vms/{vm_id}`
- `PATCH /api/management-vms/{vm_id}`
- `POST /api/management-vms/{vm_id}/start`
- `POST /api/management-vms/{vm_id}/stop`
- `POST /api/management-vms/{vm_id}/destroy`
- `GET /api/management-vms/{vm_id}/console`
- `GET /api/management-vms/{vm_id}/snapshots`
- `POST /api/management-vms/{vm_id}/snapshots`
- `POST /api/management-vms/{vm_id}/snapshots/{snapshot_id}/restore`
- `DELETE /api/management-vms/{vm_id}/snapshots/{snapshot_id}`

Events:

- `GET /api/events`

## UI

Project dashboard:

- Golden profiles.
- Active profile builds.
- Cattle batches.
- Management VMs.
- Running VMs.
- Recent event log.

Golden profile wizard:

- Configure hardware/QEMU/display.
- Show project networking as read-only.
- Configure identity media.
- Start builder VM.
- Open embedded console.
- Finalize after shutdown.

Cattle wizard:

- Select Golden Profile.
- Set count and naming pattern.
- Preview generated VMs.
- Preview inherited launch-safe defaults.
- Optionally set batch launch-safe overrides.
- Deploy batch.

Management VM wizard:

- Create a custom persistent VM.
- Configure disk/install source.
- Configure hardware/QEMU/display.
- Use project inner NIC by default.
- Optionally add one external NAT or bridge NIC.

VM detail views:

- Cattle detail:
  - Show inherited profile values.
  - Allow launch-safe overrides.
  - Show project network and assigned MAC.
  - Start, stop, reload, runtime destroy, open console.
- Management detail:
  - Show persistent disk path.
  - Show inner NIC and optional external NIC.
  - Show snapshots panel with name, created time, parent/current marker, and deletion eligibility.
  - Start, stop, runtime destroy, open console.
  - Create snapshot, restore snapshot, delete snapshot when safe.

## Test Plan

Unit tests:

- Golden profile lock rules.
- Deep-copy refinalize behavior.
- Launch-safe effective value resolution.
- RAM override changes generated QEMU `-m` arg.
- Console preference does not mutate disk artifacts.
- Cattle name generation.
- MAC and VNC port allocation.
- Cattle overlay creation paths.
- Identity-media rendering.
- First-boot mount state.
- Cattle runtime destroy preservation rules.
- Management runtime destroy preserves persistent disk.
- Management two-NIC QEMU argv generation.
- Management snapshot creation creates a new active overlay.
- Management snapshot restore creates a new active overlay from the selected snapshot.
- Management snapshot deletion refuses snapshots with dependents.
- Lifecycle state transitions allow and block the documented operations for
  projects, profiles, builds, cattle batches, cattle VMs, management VMs,
  snapshots, identity media, runtime sessions, and console sessions.
- Restart reconciliation maps stale PID, stale QMP, missing process, mismatched
  process, and stopped VM cases to documented states.
- Artifact operation preflight checks reject insufficient free space, invalid
  paths, conflicting runtime state, locked profiles, and dependent snapshots.
- Failure taxonomy maps blocked, retryable, recoverable, cleanup-needed,
  terminal, and unknown outcomes to operator recovery actions.
- Import policy rejects unsupported types, path traversal, symlink escapes, and
  duplicate destination collisions.
- QEMU extra argument policy rejects shell-style command input and host access
  patterns that are blocked in v1.
- Console allocation handles preferred-port collision, exhausted port range,
  stale session cleanup, and loopback binding.
- Event records include severity, actor, correlation id, affected artifacts,
  preserved artifacts, and remediation for destructive and partial-failure
  operations.
- Performance target checks cover cattle preview generation and event retrieval
  using the documented scale assumptions.
- Lab portability constraints hold: stored artifact paths are lab-relative not
  absolute, the lab manifest fully describes the lab, the global index rebuilds
  from manifests, qcow2 backing references resolve after the lab directory is
  moved/renamed, and `run/` files are excluded from the portable set.

API tests with QEMU mocked:

- Create project and verify default inner network.
- Create profile.
- Start builder.
- Refuse finalize while builder is running.
- Finalize after shutdown.
- Spawn cattle.
- Lock profile after cattle creation.
- Update profile launch defaults.
- Override and reset cattle launch settings.
- Reject per-cattle network edits.
- Destroy/redeploy cattle.
- Create management VM with inner NIC only.
- Create management VM with inner plus NAT NIC.
- Create management VM with inner plus bridge NIC.
- Create management VM snapshot while stopped.
- Refuse management VM snapshot while running.
- Restore management VM snapshot while stopped.
- Refuse management VM snapshot restore while running.
- Refuse deleting a snapshot with dependent overlays.
- Reject bridge NIC without bridge name.
- Block VM start when stale runtime files require reconciliation.
- Block conflicting runtime-changing operations for the same VM.
- Emit reconciliation events when recorded runtime state changes.
- Emit audit events for bridge/tap external NIC confirmation.
- Emit cleanup-needed events after partial artifact failures.
- Return filtered event history by project, severity, target, operation, status,
  and time range.
- Report progress/status for long-running finalization, deploy, restore, and
  import operations.

Manual acceptance:

- Create a project.
- Confirm default inner network is socket/mcast on loopback.
- Create `winxp_corp`.
- Boot builder from ISO.
- Configure OS through browser console.
- Shut down builder.
- Finalize profile.
- Spawn `winxp_corp_01` and `winxp_corp_02`.
- Confirm both boot as overlays backed by the Golden Profile.
- Confirm generated identity media is mounted on first boot.
- Override `winxp_corp_01` RAM/display and confirm the change applies on next start.
- Create a persistent management VM with inner network only.
- Create a persistent management VM with inner network plus NAT.
- Confirm cattle remain on the isolated inner network while the management VM can use its optional external NIC.
- Shut down a management VM, create snapshot `clean-install`, boot and make changes, shut down, restore `clean-install`, and confirm the next boot uses a fresh active overlay based on that snapshot.
- Force a cattle deploy partial failure with mocked file creation and confirm
  successful overlays remain visible, failed items are marked, and cleanup is
  explicit.
- Restart the app after marking a management VM as running and confirm missing
  QEMU process state reconciles to the documented state with an event.
- Attempt to start a VM when its preferred VNC port is in use and confirm retry
  or blocked behavior follows the documented console rules.
- Attempt an import outside the workspace and confirm the UI rejects it without
  changing records or artifacts.
- Configure a management VM bridge/tap NIC and confirm the lab-boundary warning,
  explicit confirmation, and audit event are shown.
- Confirm project dashboard, VM list, event retrieval, cattle preview, and
  long-running operation progress meet the documented performance targets or
  record the measured variance.

## Assumptions

- V1 is a trusted local tool bound to `127.0.0.1`.
- Host has `qemu-system-x86_64` and `qemu-img` available.
- QEMU socket/mcast networking is acceptable for the project inner network in v1.
- Bridge/tap mode requires existing host networking and will not create host bridges.
- Display resolution in v1 means console/display preference, not guaranteed guest OS desktop resolution.
- XP/Server 2003 sysprep-style identity media is the first supported OS-specific preset.
- Management VM snapshots are stopped-only external qcow2 snapshot chains in v1.
- A lab is a self-contained, relocatable directory; v1 honors the Lab Portability
  storage constraints, while lab export/import packaging is deferred.
