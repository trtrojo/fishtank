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
  - project/profile/batch/vm references, operation, status, message, timestamp.

Artifact layout:

- `workspace/projects/<slug>/goldens/<profile>.qcow2`
- `workspace/projects/<slug>/builds/<build_id>/disk.qcow2`
- `workspace/projects/<slug>/overlays/<vm>.qcow2`
- `workspace/projects/<slug>/management/<vm>/active.qcow2`
- `workspace/projects/<slug>/management/<vm>/snapshots/<snapshot-id>.qcow2`
- `workspace/projects/<slug>/identity/<vm>.img`
- `workspace/projects/<slug>/run/*.pid`
- `workspace/projects/<slug>/run/*.qmp`
- `workspace/projects/<slug>/isos/`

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

## Assumptions

- V1 is a trusted local tool bound to `127.0.0.1`.
- Host has `qemu-system-x86_64` and `qemu-img` available.
- QEMU socket/mcast networking is acceptable for the project inner network in v1.
- Bridge/tap mode requires existing host networking and will not create host bridges.
- Display resolution in v1 means console/display preference, not guaranteed guest OS desktop resolution.
- XP/Server 2003 sysprep-style identity media is the first supported OS-specific preset.
- Management VM snapshots are stopped-only external qcow2 snapshot chains in v1.
