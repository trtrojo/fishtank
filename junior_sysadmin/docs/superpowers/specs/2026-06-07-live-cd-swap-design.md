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
5. **Approach A — mirror the power channel.** Runtime QMP op + a single
   `media.set_cd` (one endpoint, one event) matching the existing `POST /power`
   shape. Mounting is one concept for all VM kinds; the only per-kind detail is
   which manifest field holds the path.

## Architecture

The existing `POST /api/projects/{slug}/power` endpoint is the template: a
**kind-agnostic** runtime channel addressed by `vm_id`, dispatching on `kind`
only where storage differs. Live CD swap follows the same shape — a single
`media.set_cd` does the live QMP medium-change (identical for every kind) and the
manifest write (a small per-kind field switch).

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

### 2. Mounting (`media.py`, mirrors `power.py`)

Mounting a CD is **one concept**: change the medium in the single `cd0` drive.
The only thing that varies by VM kind is *which manifest field stores the path*,
because three pre-existing dataclasses each already carry a CD field:

| kind        | manifest field        |
|-------------|-----------------------|
| slot        | `launch_config.cd`    |
| management  | `cd`                  |
| golden      | `builder.install_iso` |

That difference is three storage locations, not three behaviors — so it
collapses to a single function with a small per-kind line, mirroring how
`bulk_power` switches on `kind`:

```python
def set_cd(workspace_root, slug, kind, vm_id, index, runtime,
           cd_rel: str | None, now_iso=None) -> bool:
    # 1. validate cd_rel (None allowed): resolve inside isos/ and exist
    # 2. load manifest, write the one CD field for `kind`, save
    # 3. if running (sessions.is_running): runtime.change_medium(qmp, abs|None)
    # 4. emit a single "vm.cd" event
    # returns whether it was applied live
```

- **Validation** (`resolve_iso(root, iso_rel)`) guards that the path resolves
  inside `isos/` and the file exists; runs before any mutation. `None` (eject) is
  always allowed.
- **Persistence** uses the raw manifest layer directly — the per-kind field is a
  three-entry switch (the only place kind appears). Setting a CD path carries no
  entity invariant beyond "ISO exists in `isos/`", so it does not need to route
  through each kind's service.
- **Live apply** is identical for every kind: when the VM is running, change the
  medium; when stopped, persist only and report `applied_live=False`.

**Slot launch-spec change.** `slots._launch_spec` moves the user CD (`lc.cd`)
onto `cd_iso` (the swappable `cd0`) instead of appending it to `cds[]`, so all
three kinds feed their user CD through the single `cd0` drive. Only the
answer-media CD (`answercd`) remains in `cds[]`.

### 3. API (`app.py`)

- `GET /api/projects/{slug}/isos` → `[{name, size, mounted_by}]` listing of
  `isos/`. `mounted_by` is the list of VMs whose CD field references that ISO
  (`[{kind, id, name}]`), computed from the manifest — drives the library view's
  "mounted by" badges and the delete guard.
- `POST /api/projects/{slug}/isos?name=<file>.iso` (raw request body) → stream
  the body into `isos/<name>`; reject path traversal and non-`.iso` filenames;
  return `{name, size}`. Raw body avoids a `python-multipart` dependency.
- `DELETE /api/projects/{slug}/isos/{name}` → remove the ISO file. Refuses with
  `409` if any VM currently references it (`mounted_by` non-empty); eject it
  everywhere first.
- `POST /api/projects/{slug}/cd` with body `{kind, id, iso}` (`iso` is an
  `isos/…` relative path or `null` to eject) → calls `media.set_cd`; returns
  `{ok, applied_live}`.
- `GET /api/projects/{slug}/vms` gains a `cd` field per VM (resolved per kind) so
  the UI can show what is currently mounted.
- The existing `PATCH …/managements/{id}` `cd` field is retained for offline
  config compatibility; the live path is `POST /cd`.

### 4. UI (`web`)

- `client.ts`: `isos.list/upload/remove(slug, …)`, `cd.set(slug, {kind, id, iso})`.
- **ISO Library view** (`views/Isos.tsx`, new top-level nav entry "ISOs"): the
  primary place to manage media, independent of any console.
  - Lists every `isos/` file with size and "mounted by `<vm>`" badges.
  - Upload via a button and drag-and-drop onto the view (→ `isos.upload`).
  - Delete per row, guarded: disabled/confirmed when the ISO is mounted; the
    backend also returns `409` so the UI surfaces "eject it first".
- **Console toolbar** (`ConsoleView.tsx`) keeps a quick per-VM mount control:
  - dropdown of `isos/` files plus an "(eject)" entry,
  - **Mount** / **Eject** buttons, **Upload** button,
  - the currently-mounted ISO name.
  - Works whether the VM is running (applies live) or stopped (persists for next
    boot); the label reflects which.
- `useLab` store: ISO-list cache loaded with the lab (so the nav count shows),
  `loadIsos`/`uploadIso`/`deleteIso`/`setCd` actions; reflect the per-VM `cd`
  from `/vms`.

## Testing

- **`build_qemu_argv`**: empty `cd0` device always present; with an initial
  medium it adds `file=` + `-boot order=dc`; `answercd` remains a separate
  device; behavior unchanged for floppies and NICs.
- **`change_medium`**: pure command-shaping helper tested directly (mount vs
  eject argument dicts). `FakeRuntime.change_medium` records calls for service
  tests.
- **`media.set_cd`**: writes the correct manifest field for each kind
  (slot/management/golden); applies live via `FakeRuntime` and returns
  `applied_live=True` when running; persists only and returns `False` when
  stopped; `resolve_iso` rejects paths outside `isos/`.
- **Endpoints**: `/cd` reports `applied_live` for each kind; isos list reports
  `mounted_by`; upload rejects traversal and non-`.iso` names; delete removes an
  unmounted ISO and returns `409` for a mounted one.

## Out of scope

- Multiple simultaneous swappable CD drives per VM (one `cd0` is enough for
  "mount as needed").
- Mounting arbitrary host paths outside the project `isos/` library.
- Making the answer-media CD swappable.
