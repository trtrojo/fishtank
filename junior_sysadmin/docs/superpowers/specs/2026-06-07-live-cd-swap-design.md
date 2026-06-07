# Live CD swapping for all VM kinds — Design

**Date:** 2026-06-07
**Status:** Approved, pending implementation plan

## Goal

Let an operator mount and eject ISOs into any running VM at any time —
arbitrarily, without stopping the guest. Today CD media is fixed at launch
(`cd_iso` for management VMs and golden builders, `cds[]` for slots), and the
M2b slots plan explicitly deferred live hot-swap (it cited the need for
version-specific QMP `blockdev-change-medium` wiring). This design delivers it
uniformly across **slots, management VMs, and golden builders**.

## Decisions (settled during brainstorming)

1. **Always-present empty CD drive.** Every VM launches with exactly one
   removable CD-ROM device, present whether or not a CD is configured. Mount and
   eject become pure runtime medium-changes — no device hot-add, no stop/start.
2. **ISO source = project `isos/` library + upload.** The UI mounts any ISO
   already in the project's `isos/` directory, and can upload a new ISO into
   `isos/` from the browser.
3. **Persist to manifest.** A live mount/eject updates the VM's stored CD field,
   so the same ISO re-mounts on next boot. One concept: "the mounted CD" = the
   manifest CD field, kept in sync with the running guest.
4. **All VM kinds, including builders.** Golden builders get live swap too;
   their "mounted CD" field is `builder.install_iso`, so a swap overwrites the
   recorded installer reference (accepted).
5. **Approach A — mirror the power channel.** Runtime QMP op + kind-agnostic live
   helper + per-kind persistence + one kind-dispatched endpoint, matching the
   existing `POST /power` shape.

## Architecture

The existing `POST /api/projects/{slug}/power` endpoint is the template: a
**kind-agnostic** runtime channel addressed by `vm_id`, while *start* and
persistence are **kind-dispatched**. Live CD swap needs both halves — a live QMP
medium-change (kind-agnostic) and a manifest update (kind-specific).

### 1. Runtime layer (`runtime.py`)

**Always-present swappable drive.** `build_qemu_argv` always emits one removable
CD-ROM with a stable qdev id so QMP can address it:

```
-drive if=none,id=cd0,media=cdrom[,file=<iso>,read-only=on]
-device ide-cd,drive=cd0,id=cd0dev
```

- `LaunchSpec.cd_iso` becomes the *initial medium* of `cd0` (empty when `None`).
- `-boot order=dc` is added **only** when an initial medium is present. This
  preserves today's builder/management boot-from-CD behavior; an empty drive
  falls through to the default disk boot.
- The CD lives on the IDE bus regardless of `LaunchSpec.disk_bus`.
  **Assumption:** an `ide-cd` device is valid alongside any main-disk bus
  (`ide`/`virtio`/etc.) in our configurations. If a future golden uses a bus
  where this conflicts, revisit.
- The slot **answer-media CD** (`answercd`, carried in `cds[]`) is *not*
  user-swappable and is left exactly as-is — it is the unattended-install answer
  disk, a separate fixed device.

**New runtime op.** Added to the `Runtime` Protocol, `QemuRuntime`, and
`FakeRuntime`:

```python
def change_medium(self, qmp_path: Path, iso_path: str | None) -> None
```

- `iso_path is None` → QMP `eject {id: "cd0dev", force: true}` (force opens a
  guest-locked tray).
- otherwise → QMP `blockdev-change-medium {id: "cd0dev", filename: <iso>,
  format: "raw", read-only-mode: "read-only"}` (handles tray open → insert →
  close).

The command-dict shaping is factored into a **pure helper** (e.g.
`_medium_command(iso) -> (command, arguments)`) so it can be unit-tested without
a live QMP socket. `cd0dev` is a module constant.

### 2. Kind-agnostic live channel (`media.py`, mirrors `power.py`)

```python
def set_medium(lab_root: Path, vm_id: str, runtime: Runtime,
               iso_abs: str | None) -> bool
```

- If the VM is running (`sessions.is_running`), read its session, call
  `runtime.change_medium(qmp_path, iso_abs)`, return `True`.
- If not running, do nothing and return `False` (caller persists only).

```python
def resolve_iso(root: Path, iso_rel: str) -> Path
```

- Guards that `iso_rel` resolves inside `isos/` (reuses `paths.resolve` plus an
  `isos/`-prefix check) and that the file exists. Raises on violation.

### 3. Persistence (per-kind `set_cd`)

Each service updates its own manifest field, saves, applies live if running, and
emits an event. Validation (`resolve_iso`) runs before any mutation.

| Kind        | Service        | Manifest field          |
|-------------|----------------|-------------------------|
| slot        | `slots`        | `launch_config.cd`      |
| management  | `management`   | `cd`                    |
| golden      | `goldens`      | `builder.install_iso`   |

Shape (per kind):

```python
def set_cd(workspace_root, slug, vm_id, index, runtime,
           cd_rel: str | None, now_iso=None):
    # 1. validate cd_rel (None allowed) via media.resolve_iso
    # 2. load manifest, update the kind's CD field, save
    # 3. media.set_medium(root, vm_id, runtime, abs path or None)
    # 4. emit "<kind>.cd" event
```

**Slot launch-spec change.** `slots._launch_spec` moves the user CD (`lc.cd`)
onto `cd_iso` (the swappable `cd0`) instead of appending it to `cds[]`. Only the
answer-media CD (`answercd`) remains in `cds[]`.

### 4. API (`app.py`)

- `GET /api/projects/{slug}/isos` → `[{name, size}]` listing of `isos/`.
- `POST /api/projects/{slug}/isos` (multipart upload) → save the file into
  `isos/`; reject path traversal and non-`.iso` filenames; return the updated
  listing.
- `POST /api/projects/{slug}/cd` with body `{kind, id, iso}` (`iso` is an
  `isos/…` relative path or `null` to eject) → dispatch to the per-kind `set_cd`
  using the same `kind`-switch as `bulk_power`; returns `{ok, applied_live}`.
- `GET /api/projects/{slug}/vms` gains a `cd` field per VM (resolved per kind) so
  the UI can show what is currently mounted.
- The existing `PATCH …/managements/{id}` `cd` field is retained for offline
  config compatibility; the live path is `POST /cd`.

### 5. UI (`web`)

- `client.ts`: `isos.list(slug)`, `isos.upload(slug, file)`,
  `cd.set(slug, {kind, id, iso})`.
- **Console toolbar** (`ConsoleView.tsx`) — already kind-agnostic and already
  driving `L.power`: add a CD control:
  - dropdown of `isos/` files plus an "(eject)" entry,
  - **Mount** / **Eject** buttons,
  - **Upload** button (hidden file input → `isos.upload` → refresh list + select),
  - the currently-mounted ISO name.
  - Works whether the VM is running (applies live) or stopped (persists for next
    boot); the label reflects which.
- `useLab` store: ISO-list cache and a `setCd` action; reflect the per-VM `cd`
  from `/vms`.

## Testing

- **`build_qemu_argv`**: empty `cd0` device always present; with an initial
  medium it adds `file=` + `-boot order=dc`; `answercd` remains a separate
  device; behavior unchanged for floppies and NICs.
- **`change_medium`**: pure command-shaping helper tested directly (mount vs
  eject argument dicts). `FakeRuntime.change_medium` records calls for service
  tests.
- **`media.set_medium`**: applies live and returns `True` when running; no-op and
  `False` when stopped. `resolve_iso` rejects paths outside `isos/`.
- **`slots`/`management`/`goldens` `set_cd`**: persists the correct field; applies
  live via `FakeRuntime` when running; rejects out-of-`isos/` paths.
- **Endpoints**: `/cd` dispatches per kind and reports `applied_live`; isos
  list/upload; upload rejects traversal and non-`.iso` names.

## Out of scope

- Multiple simultaneous swappable CD drives per VM (one `cd0` is enough for
  "mount as needed").
- Mounting arbitrary host paths outside the project `isos/` library.
- Making the answer-media CD swappable.
