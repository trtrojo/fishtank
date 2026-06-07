# Handoff: Junior Sysadmin — "Mission Control" UI

## Overview

Junior Sysadmin is a local, single-operator web tool for building and running isolated
Windows VM labs on QEMU/KVM (malware analysis, security testing, reproducible Windows
environments). This handoff covers a **full redesign of its single-page web UI** into a
dense, professional infra-ops console codenamed **"Mission Control"**: a persistent left
sidebar + workspace, a live VM control panel with an inspector, and dedicated views for
Goldens, Slots, Management VMs, the focused VNC Console, and the Events audit log.

It replaces the original unstyled, single-column scrolling page. No backend behavior
changes — this is a presentation-layer redesign over the **existing REST API** (endpoints
mapped in the "API mapping" section below, taken from the current `static/app.js`).

---

## About the design files

The files in `prototype/` are a **design reference built in HTML/React** — a working
prototype that demonstrates the intended look, layout, states, and interactions. **They
are not meant to be shipped as-is.** The task is to **recreate this design in the project's
own front-end environment** using its established patterns.

The current app ships a **no-build static SPA** (`junior_sysadmin/static/` — plain
`index.html` + vanilla `app.js` + `style.css`, served by FastAPI). Two valid paths:

- **Stay no-build / vanilla (recommended to match current stack):** Recreate the markup and
  CSS from this spec, and port the existing imperative `app.js` fetch/render logic into the
  new DOM structure. The prototype's React is only a convenience for the mock — all the
  behavior it shows already exists in `app.js`.
- **Adopt a build step:** If you'd rather introduce React/Vite, the prototype's component
  structure (`app-ui`, `app-store`, `app-shell`, views) ports almost directly; replace the
  mock `useLab()` store with real `fetch` calls to the endpoints below.

Either way, treat the prototype's mock data and the in-memory `useLab` store as a **stand-in
for the real API** — wire the same actions to the real endpoints.

## Fidelity

**High-fidelity.** Final colors, typography, spacing, iconography, status language, and
interaction details are all specified below and should be reproduced precisely. The VM
"screens" (the little Windows-setup / desktop / router thumbnails) are **CSS placeholders**
standing in for live VNC frames — in production they are real JPEG-over-WebSocket streams
and screenshots from the existing console multiplexer; do not recreate the placeholder
artwork, just keep the same framed container, aspect ratio, and overlays.

---

## Design language (read this first)

- **Two type families only:**
  - **IBM Plex Sans** — all UI prose, headings, labels, button text.
  - **IBM Plex Mono** — every machine identifier: VM names, hostnames, MACs, IPs, VNC
    ports, timestamps, operation names, network params, field captions. This mono/sans
    split is the core of the aesthetic — it makes the tool read like an instrument.
- **Density:** dense, expert-facing. Base font size 13px; many labels 9–11px. Generous use
  of `flex`/`grid` with `gap`. Cards have tight padding (8–14px).
- **One status language** used identically everywhere (badges + a colored dot/lock):

  | Status | Applies to | Color token | Treatment |
  |---|---|---|---|
  | `RUNNING` | any running VM | green | solid dot + colored border |
  | `BUILDING` | golden in `draft` state while its builder VM runs | amber | pulsing dot |
  | `SEALED` | golden in `ready` state (read-only master) | green | lock glyph |
  | `DRAFT` | golden draft, not running | txt3 (grey) | outline only |
  | `DEPLOYED` | slot with an overlay, not running | accent (blue) | accent fill |
  | `EMPTY` | slot with no overlay | txt3 (grey) | **dashed** border |
  | `STOPPED` | management VM, not running | txt3 (grey) | outline only |
  | `PAUSED` | any paused VM | amber | solid |
  | `STARTING… / STOPPING… / REBOOTING… / PAUSING… / RESUMING…` | transient power state | amber | pulsing dot + spinner over thumbnail |

  Badge style: `font: 600 9px/1 'IBM Plex Mono'; letter-spacing: .4px; padding: 2px 6px;
  border-radius: 4px;` color = the status color, background = the status color at ~14–16%
  alpha (`*Soft` tokens), border = solid 1px of the status color (or dashed/none per table).

- **Accent = blue.** Primary actions, selection, active nav, focused inputs.
- **Theme:** full **dark (default) and light** support via a token swap. A segmented
  `dark | light` toggle lives at the bottom of the sidebar; choice persists.

---

## Design tokens

Colors are authored in **OKLCH**. Two complete themes. (Token names match the prototype's
`tokens(theme)` in `app-ui.jsx`.)

### Dark (default)
```
app        oklch(0.168 0.012 255)   // app background
panel      oklch(0.205 0.014 255)   // cards, raised surfaces
raised     oklch(0.247 0.015 255)   // inputs, segmented bg, icon buttons
rail       oklch(0.185 0.013 255)   // sidebar / inspector background
line       oklch(0.31 0.015 255)    // strong borders
lineSoft   oklch(0.26 0.013 255)    // hairline borders / dividers
txt        oklch(0.96 0.006 255)    // primary text
txt2       oklch(0.72 0.013 255)    // secondary text
txt3       oklch(0.55 0.013 255)    // tertiary / captions
accent     oklch(0.64 0.16 255)     // blue — actions, selection
accentSoft oklch(0.64 0.16 255 / .16)
green      oklch(0.76 0.15 150)     // running / sealed
amber      oklch(0.80 0.14 75)      // building / transitions / warnings
red        oklch(0.66 0.19 25)      // force-off / destructive
greenSoft  oklch(0.76 0.15 150 / .15)
amberSoft  oklch(0.80 0.14 75 / .16)
redSoft    oklch(0.66 0.19 25 / .16)
shadow     0 1px 2px rgba(0,0,0,.3), 0 8px 24px rgba(0,0,0,.22)
```

### Light
```
app        oklch(0.965 0.004 255)
panel      oklch(0.998 0.001 255)
raised     oklch(0.975 0.003 255)
rail       oklch(0.985 0.003 255)
line       oklch(0.885 0.006 255)
lineSoft   oklch(0.93 0.005 255)
txt        oklch(0.27 0.015 255)
txt2       oklch(0.46 0.012 255)
txt3       oklch(0.62 0.012 255)
accent     oklch(0.55 0.17 255)
accentSoft oklch(0.55 0.17 255 / .12)
green      oklch(0.55 0.14 150)
amber      oklch(0.62 0.13 72)
red        oklch(0.56 0.19 25)
greenSoft  oklch(0.55 0.14 150 / .12)
amberSoft  oklch(0.62 0.13 72 / .14)
redSoft    oklch(0.56 0.19 25 / .1)
shadow     0 1px 2px rgba(20,28,45,.06), 0 4px 14px rgba(20,28,45,.05)
```

### Type scale
```
Font families : 'IBM Plex Sans' (UI), 'IBM Plex Mono' (identifiers)
                Google Fonts weights loaded: 400, 500, 600, 700 for both.
Page title    : 16px / 600 / -0.2px tracking         (e.g. "Control panel")
Page subtitle : 11.5px / 400 / txt3
Section caption (mono, uppercase) : 9–9.5px / 500 / +0.5px tracking / txt3
VM name (card): 12.5px / 600 / mono
VM name (row / inspector): 14–16px / 600 / mono
Body / button : 12.5px / 500 / sans
Status badge  : 9px / 600 / mono / +0.4px
Tag / chip    : 9.5px / mono / outlined
Meta / mono rows : 10.5–11.5px / mono
Base          : 13px / sans
```

### Spacing, radius, misc
```
Radius        : inputs/buttons 7px · cards 8px · panels/wells 10px · icon buttons 6px · badges/tags 4px
Card padding  : grid card 8–10px · row card 12–14px
Gaps          : toolbar/cluster 6–14px · grid gap 12px
Sidebar width : 218px (fixed)
Inspector width : 326px (fixed)
Top bar height : 52px · console header 50px · console power bar 56px
Grid card min : minmax(244px, 1fr), auto-fill
Thumbnail aspect : 4 / 3, background #000, 1px lineSoft border, radius 5px
Icon buttons  : 26×26px
Animations    : pulse 1.4s ease-in-out infinite (status dots) · spin 0.8s linear (transitions)
                power transition settles after ~1050ms (reboot ~1500ms)
Button hover  : brightness(1.08) on non-danger; danger fills solid red on hover
Scrollbar     : 10px, thumb rgba(128,140,160,.32), radius 6, transparent track
```

---

## App shell / layout

```
┌───────────┬─────────────────────────────────────────────────────────┐
│  SIDEBAR  │  TOP BAR  (breadcrumb · search/⌘K · Reset)                │
│  218px    ├─────────────────────────────────────────────────────────┤
│           │                                                           │
│  brand    │   ACTIVE VIEW                                             │
│  project  │   (Control panel | Goldens | Slots | Management |         │
│  switcher │    Events | Console)                                      │
│  nav      │                                                           │
│  …        │                                                           │
│  vitals   │                                                           │
│  theme    │                                                           │
└───────────┴─────────────────────────────────────────────────────────┘
```

Root: `display:flex; height:100vh; overflow:hidden;`. Sidebar fixed-width; the right side is
a flex column (top bar + scrollable view). `#root` owns the viewport; individual views scroll
internally (`overflow:auto`), the shell does not.

### Sidebar (background = `rail`, right border `lineSoft`)
1. **Brand** (header, bottom border `lineSoft`): 27×27 rounded-7 accent square with mono
   `jr` (white), then "Junior Sysadmin" (13px/600) over "LAB MANAGER" (9px mono, +0.5px, txt3).
2. **Project switcher** — caption "PROJECT"; a `raised` button showing a green dot + the
   active project slug (mono) + a chevron that rotates 90° when open. Click toggles a
   dropdown (absolute, `panel` bg, shadow) listing all projects (green dot on active) and a
   disabled-looking "＋ New project…" row. Selecting a project switches context.
3. **Nav** — items: **Control panel**, **Goldens**, **Slots**, **Management VMs**, **Events**.
   Each row: label left, a mono count right (VM counts; Events has none). Active item:
   `accentSoft` background, 2px left accent border, txt color + 600 weight. Inactive: txt2.
   Labels are `white-space:nowrap; overflow:hidden; text-overflow:ellipsis`.
4. **Spacer** (flex:1).
5. **Lab vitals** (top border): caption "ISOLATED NETWORK"; mono rows `subnet` and `mcast`
   (right-aligned values); then two vitals "● N running" (green) / "● N stopped" (txt3) where
   counts are derived live from VM state.
6. **Theme toggle** — a `dark | light` segmented control (the shared Segmented component).

### Top bar (height 52, bottom border `lineSoft`; light theme: `panel` bg)
- Left: breadcrumb `‹active-slug› / ‹current view name›` in mono (slug in txt3, view in txt).
- Right: a faux search field (`raised`, 230px) — magnifier icon, "Search or run command…",
  and a `⌘K` key cap. (Placeholder in the mock; see "Next steps" for the real palette.)
- Far right: **Reset** button (refresh icon) — in the prototype this resets demo data; in
  production this is your global **Refresh** (re-fetch all panels).

---

## Screens / views

### 1. Control panel  (default view, route `overview`)
Two columns: a scrollable **VM grid** (left, flex:1) and a fixed **inspector** (right, 326px,
`rail` bg, left border).

**Header row:** title "Control panel" + subtitle "Every VM across goldens, slots &
management"; right-aligned a segmented filter **All · Goldens · Slots · Mgmt**.

> Note: `GET /vms` returns **only draft goldens** (those with a live builder). Sealed/`ready`
> goldens are read-only masters, not VMs, and never appear in this grid or the "Goldens" filter.

**Selection action bar** (only when ≥1 card selected): an `accentSoft` bar, 1px accent
border, radius 8, containing a check chip, "N selected", a divider, then **Start · Shutdown ·
Reboot · Ctrl+Alt+Del · Clear**, a spacer, and a right-aligned **Force off** (danger). Each
button acts on all selected VMs.

**Grid:** `grid-template-columns: repeat(auto-fill, minmax(244px, 1fr)); gap:12px`. Card
(`panel` bg, radius 8, soft border, shadow):
- **Header row** (8–10px padding): a 15×15 checkbox (accent when checked, white check glyph;
  `stopPropagation` so it doesn't also trigger inspect), the VM **name** (mono 12.5/600,
  nowrap+ellipsis), and a kind **Tag** (`golden`/`slot`/`mgmt`, mono outlined).
- **Thumbnail** (4:3, #000, inset 10px, radius 5): the live screen. Overlays: a green
  "running" dot top-right (running, not transitioning); a centered spinner + dimmed screen
  while transitioning; clicking a *running* thumbnail opens the **Console**.
- **Footer row:** the **StatusBadge**, a mono meta string (`:vncPort` when running, else IP),
  and quick **icon buttons**: running → `term` (console), `reboot`, `power` (red, force off);
  stopped → `play` (green, start) — except an **empty slot** shows `plus` (deploy).
- **Whole card** click → set this VM as the inspector target (`accent` border when inspected;
  `1.5px accent outline` when selected).

**Inspector** (right column):
- Empty state: a magnifier tile + "No VM selected" / "Click a card to inspect…".
- Populated: caption "INSPECTOR"; VM name (mono 16/600, nowrap) + StatusBadge; a subtitle
  describing the noun (e.g. "Slot · disposable overlay on win10-22h2"). Then a 4:3 thumbnail
  (with a "live · 6 fps" pill when running, spinner when transitioning). Then a **mono key/value
  table** whose rows depend on kind:
  - slot: hostname, mac, golden, role, disk = "overlay (disposable)", vnc  (no IP — API has none)
  - golden: os, state, disk = "N GB master", sealed = yes/no, vnc
  - mgmt: external nic = "user / NAT" | "none", ram, cpu, cd, disk = "persistent", vnc  (no role/ip)
  - Keys are txt3/nowrap; values txt/right-aligned/ellipsis.
- An action cluster (varies by running/kind): Console · Reboot · Shutdown · (slot) Reset ·
  Force off, or Start · (golden draft) Finalize · (slot deployed) Reset.
- Bottom (top border): caption "HISTORY — ‹name›" and up to 4 recent events that mention this
  VM (green/amber dot + `HH:MM:SS` + operation), or "No recent activity."

### 2. Goldens  (route `goldens`)
Single scrolling column, 22px horizontal padding.
- **Create bar** (`rail` well, radius 10): fields **Golden name**, **Install ISO path (host)**,
  **Disk GB** (number), and a primary **＋ Create draft**. Each field = mono caption + mono input.
- **Row cards** (full-width, left border = status color): an 86×62 thumbnail; a block with the
  name (mono 14/600, nowrap) + StatusBadge + (running) a `VNC 127.0.0.1:port` tag, and a
  subtitle `‹os› · ‹N› GB master disk`; a **lifecycle rail** `DRAFT → BUILD → SEAL` (dots fill
  green for completed steps, amber for the current step, connectors green when passed); and a
  right-aligned action cluster by state:
  - draft, not running → **Start builder** (primary) · **Finalize** (lock)
  - running → **Console** (primary) · **Stop**
  - ready → **Clone**
  - always → a subtle trash icon button (delete)
- Empty state: dashed well "No goldens yet — create a draft from an install ISO."

### 3. Slots  (route `slots`)
- **Create bar:** **Slot name**, **Hostname**, **Role (optional)**, **Bound golden** (a native
  `<select>` of *sealed* goldens only — disabled with "no sealed goldens" if none), primary
  **＋ Create slot**.
- **Row cards** (left border = status color): 86×62 thumbnail; name (mono 14/600) + StatusBadge;
  a row of mono **Tags** — `host WIN-A01`, `← golden`, `mac`, and `role` when set (no `ip` — the API
  has none); right-aligned actions by state (plus an **Edit** button when stopped → inline editor for
  hostname + role, wiring `PATCH /slots/{id}`):
  - empty → **Deploy overlay** (primary) · trash
  - deployed, not running → **Start** (primary) · **Reset** · **Undeploy**
  - running → **Console** (primary) · **Reset** · **Stop**

### 4. Management VMs  (route `mgmt`)
- **Create bar:** **Name**, **Install ISO (optional)**, **Disk GB**, **RAM MB**, **vCPU**, an
  **Internet (NAT)** checkbox (custom 16×16 accent check), primary **＋ Create VM**. NAT maps to
  `external_nic: {mode:"user"}` (a dict, not a bool); RAM/vCPU map to `hardware:{ram_mb,cpu}`.
- **Row cards:** thumbnail; name + StatusBadge + (if NAT) an accent **NAT** tag + (running) VNC
  tag; subtitle `‹ram› MB · ‹cpu› vCPU · isolated|user/NAT` (+ CD name when an ISO is mounted) —
  there is **no role/ip** server-side; an inline **snapshot tree**; right actions:
  - running → **Console** (primary) · **Stop**
  - stopped → **Start** (primary) · **Snapshot** (camera) · **Edit** · trash. **Edit** reveals an
    inline editor (RAM, vCPU, CD/tools ISO, NAT) wiring `PATCH /managements/{id}`.
- **Snapshot tree well** (`raised`/tinted, radius 7): caption "SNAPSHOT TREE · offline disk-only";
  then snapshot **nodes** laid out horizontally with `→` separators. Each node (mono 10.5px pill):
  - the **active parent** node — the snapshot the live overlay currently sits on, i.e. the VM's
    `currentParent` — is marked with a leading `●` and rendered with `accentSoft` bg + accent
    border; others are plain outlined. (A node's own `parent` field is its parent snapshot's id,
    the tree edge — restore re-points `currentParent` and branches.)
  - a **lock** glyph (amber) if `protected`. The node's `description` shows as a hover title.
  - when the VM is **stopped**, inline icon affordances appear inside each node: **Restore**
    (only on non-active nodes), **Protect/Unprotect** (lock toggle), **Delete** (only when
    *not* protected). When running, snapshots are read-only (no affordances).
  - "no snapshots" text if the tree is empty.

### 5. Console  (route `console`)
Full-height column replacing the workspace (sidebar stays). Opened via any "Console" button or
by clicking a running thumbnail.
- **Header** (height 50): `‹slug› /` (mono txt3) + VM **name** (mono 14/600, nowrap) +
  StatusBadge + a mono line `‹kind› · VNC 127.0.0.1:port` (or "not running"); right: **Ctrl+Alt+Del
  · Win · Alt+Tab**, divider, **Close ✕** (returns to Control panel).
- **Viewport** (flex:1, 18px padding): a #000 framed area (radius 8, line border). When running:
  a centered 4:3 screen at `min(78%, 760px)`; a top-left pill "● connected · jpeg-over-ws · 6 fps ·
  1 viewer" (nowrap); a bottom centered hint "click to capture keyboard & mouse". When not
  running: centered mono "(not running)".
- **Power bar** (height 56, top border): caption "POWER" then **Shutdown · Reboot · Pause ·
  Resume · Ctrl+Alt+Del**, spacer, **Force off** (danger).

### 6. Events  (route `events`)
- Header: title "Events" + subtitle `Per-lab audit log · events.jsonl · ‹N› entries`; right a
  segmented filter **All · Info · Warnings**.
- A `panel` table (radius 10): mono header row `SEV · TIMESTAMP · OPERATION · MESSAGE` (col
  widths 70 / 168 / 200 / flex). Each row: a colored dot + severity (green=info, amber=warning),
  full ISO-ish timestamp (`2026-06-07T16:34:29Z`), the operation name in **accent** (e.g.
  `golden.builder.start`), and the message (txt2, ellipsis). Newest first.

---

## Interactions & behavior

- **Selection (Control panel):** card checkbox toggles membership in a selection set; the bulk
  bar appears when non-empty; "Clear" empties it. Clicking a card body (not the checkbox) sets
  the **inspector** target without selecting.
- **Power actions** (`start`, `shutdown`, `reboot`, `pause`, `resume`, `cad`, `off`): in the
  prototype these animate — set a transient label (`STARTING…` etc.), show a spinner over the
  thumbnail, then settle after ~1050ms (reboot ~1500ms) to the final running/paused/stopped
  state and append an event. **In production**, replace the timer with the real POST + a
  re-fetch (the panel already polls every 3s in `app.js`). `Force off` is immediate; `Ctrl+Alt+Del`
  logs only.
- **Lifecycle transitions** drive the badges and lifecycle rail directly off state — no extra UI
  wiring needed beyond reflecting the API's `state`/`running` fields.
- **Theme toggle** swaps the entire token set and persists the choice.
- **Project switch** clears selection/inspector/console and reloads that lab's panels.
- **Every mutating action appends an Event** (severity, timestamp, operation, message) — mirror
  the backend's `events.jsonl`; the prototype fakes it client-side.
- **Hover:** buttons brighten (`brightness(1.08)`); danger buttons fill solid red; icon buttons
  gain a border + `raised` bg.
- **Reduced motion:** pulse/spin are decorative; gate them behind
  `@media (prefers-reduced-motion: no-preference)` in production.

---

## State management

The prototype centralizes everything in `app-store.jsx` → `useLab()`. Shape:

- **Persisted** (localStorage `jr.lab.v3`): `theme`, `activeSlug`, `labs` (per-project
  `{ goldens[], slots[], mvms[], events[], clock }`).
- **Ephemeral:** `view`, `consoleUid`, `selected[]` (array of `"kind:id"` uids),
  `inspectUid`.

A VM is addressed by **uid = `"golden:g3" | "slot:s1" | "mgmt:m1"`**. Object shapes:

- **golden:** `{ id, name, os, state:"draft"|"ready", running, vnc?, size, screen, transition? }`
- **slot:** `{ id, name, host, goldenId, golden, role?, mac, state:"empty"|"deployed", running, vnc?, screen, transition? }`
  — **no `ip`**: the API exposes none. `mac` and `role` come from `identity.{mac,role}`; `golden`
  is the bound golden's name, resolved client-side from `goldenId`.
- **mgmt:** `{ id, name, externalNic:{mode:"user"}|null, hardware:{ram_mb,cpu}, cd:path|null, currentParent:(snapshot id|null), running, vnc?, screen, snapshots:[{id,label,description,parent:(id|null),protected}], transition? }`
  — **no `role`/`ip`**: the API returns neither. NAT is the `externalNic` **dict** (not a bool); the
  active snapshot the live overlay sits on is `currentParent`; each snapshot's `parent` is *its parent
  snapshot id* (the tree edge), not a boolean.
- **event:** display uses `{ id, sev:"info"|"warning", ts, op, msg }`; the real `events.jsonl` carries
  more per entry (`status`, `target_type`/`target_id`, `affected_artifacts`, `preserved_artifacts`,
  `remediation`, `correlation_id`) — surface as needed.

For production, **delete the mock store** and bind these same actions/fields to the API. "Running"
is never stored server-side — it's reconciled from the host; treat the API's reported `running`
as source of truth and poll.

---

## API mapping (existing endpoints, from `static/app.js`)

Wire each UI action to the current REST API (all under `/api`):

```
Projects     GET    /projects
             POST   /projects                         {name}
             DELETE /projects/{slug}
             GET    /projects/{slug}/events

Goldens      GET    /projects/{slug}/goldens
             GET    /projects/{slug}/goldens/{id}
             POST   /projects/{slug}/goldens          {name, install_iso, disk_size_gb}
             POST   /projects/{slug}/goldens/{id}/start
             POST   /projects/{slug}/goldens/{id}/stop        {force:true}
             POST   /projects/{slug}/goldens/{id}/finalize    {confirm_generalized:true}
             POST   /projects/{slug}/goldens/{id}/clone       {name}
             DELETE /projects/{slug}/goldens/{id}

Slots        GET    /projects/{slug}/slots
             GET    /projects/{slug}/slots/{id}
             POST   /projects/{slug}/slots             {name, hostname, golden_id, role?}
             PATCH  /projects/{slug}/slots/{id}         {hostname?, role?, launch_config?, answer_media?}
             POST   /projects/{slug}/slots/{id}/deploy
             POST   /projects/{slug}/slots/{id}/undeploy
             POST   /projects/{slug}/slots/{id}/start
             POST   /projects/{slug}/slots/{id}/stop          {force:true}
             POST   /projects/{slug}/slots/{id}/reset
             DELETE /projects/{slug}/slots/{id}

Mgmt VMs     GET    /projects/{slug}/managements
             GET    /projects/{slug}/managements/{id}
             POST   /projects/{slug}/managements       {name, install_iso?, disk_size_gb, ram_mb, cpu, external_nic?}
             PATCH  /projects/{slug}/managements/{id}   {external_nic?, cd?, hardware?}  // toggle NAT, mount/eject ISO, resize RAM/CPU
             POST   /projects/{slug}/managements/{id}/start
             POST   /projects/{slug}/managements/{id}/stop    {force:true}
             DELETE /projects/{slug}/managements/{id}
  Snapshots  POST   /projects/{slug}/managements/{id}/snapshots            {label, description?}
             POST   /projects/{slug}/managements/{id}/snapshots/{sid}/restore
             PATCH  /projects/{slug}/managements/{id}/snapshots/{sid}       {protected}
             DELETE /projects/{slug}/managements/{id}/snapshots/{sid}

Control      GET    /projects/{slug}/vms
  Power      POST   /projects/{slug}/power              {action, vms:[{id,kind}]}
                    action ∈ start|shutdown|reboot|pause|resume|cad|off
Console      VNCViewer basePath: /projects/{slug}/{kind}/{id}/console
  Screenshot GET    /projects/{slug}/{kind}s/{id}/console/screenshot?t=‹ts›
```

Notes: list endpoints return per-VM `state`, `running`, and `session.vnc_port` (when running).
The bulk power endpoint returns `{results:[{id, ok, error?}]}` — surface failures (the mock
omits this). The console uses the **existing vendored VNC multiplexer** (`vnc-viewer.js`,
`VNCViewer` class) — keep it; the redesign only restyles the surrounding chrome.

---

## Assets

- **Fonts:** IBM Plex Sans + IBM Plex Mono (Google Fonts, weights 400/500/600/700). Self-host in
  production.
- **Icons:** ~16 inline SVG glyphs (play, stop, reboot, pause, term, power, plus, refresh, camera,
  lock, trash, clone, restore, link, chevron, search, check, x) defined as path data in
  `app-ui.jsx` (`ICONS` / `SvgIcon`). 16×16 viewBox, 1.5px stroke or filled. Swap for your icon
  set if you have one.
- **VM screens:** CSS placeholders only (`shared.jsx` `FakeScreen`) — **not** production assets.
  Replace with the real VNC stream/screenshot.
- **Logo:** the `jr` monogram square is CSS, not an image.

---

## Files in this bundle (`prototype/`)

- `Junior Sysadmin.html` — entry; loads React 18 + Babel (CDN) and mounts the app shell.
- `app-ui.jsx` — `tokens(theme)`, `statusMeta()`, `SvgIcon`/`ICONS`, `Btn`, `IconBtn`,
  `StatusBadge`, `Tag`, `Field`/`inputStyle`, `Segmented`, `Spinner`. **The token + component
  source of truth.**
- `app-store.jsx` — `useLab()` mock store: seed data, state machine, power transitions, event
  logging, persistence. Replace with API calls in production.
- `app-shell.jsx` — `Sidebar`, `ProjectSwitcher`, `TopBar`.
- `app-views.jsx` — `ControlPanelView`, `VmCard`, `Inspector`, `ConsoleView`.
- `app-views2.jsx` — `GoldensView`, `SlotsView`, `ManagementView` (+ `SnapshotTree`),
  `EventsView`, lifecycle rail, create bars.
- `shared.jsx` — `FakeScreen` placeholder renderer (reference only).

To run the prototype: open `Junior Sysadmin.html` in a browser (needs internet for the CDN
React/Babel/fonts). State persists in localStorage; the top-bar **Reset** restores seed data.

---

## Suggested next steps (not yet in the design)

⌘K command palette (the search field is currently a placeholder); confirm dialogs for
destructive actions (delete / force-off / reset); keyboard shortcuts; surfacing bulk-power
partial failures; and an optional desktop-window frame around the console.
