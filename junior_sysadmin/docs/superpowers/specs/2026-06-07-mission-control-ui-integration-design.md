# Design: Mission Control UI integration

**Date:** 2026-06-07
**Status:** Approved — ready for implementation planning
**Topic:** Replace the vanilla static SPA with the "Mission Control" React UI, wired to the existing REST API.

---

## 1. Overview

Junior Sysadmin currently ships a no-build vanilla SPA (`junior_sysadmin/static/`:
`index.html` + `app.js` + `style.css` + the vendored `vnc-viewer.js`). A high-fidelity
redesign — "Mission Control" — exists as a React/Babel prototype in
`junior_sysadmin/design/prototype/` and has been reconciled to match the real API shapes.

This project replaces the vanilla UI with a production build of that prototype: a
**React + Vite + TypeScript** single-page app, served by the unchanged FastAPI backend,
talking to the existing REST API. **No backend behavior or endpoints change** — this is a
presentation-layer swap.

The prototype is the visual source of truth (layout, tokens, status language, interactions);
this spec covers how to turn it into a real, API-backed app and cut over to it.

---

## 2. Goals / non-goals

### Goals
- Ship the Mission Control look and all six views (Control panel, Goldens, Slots, Management,
  Console, Events) as a real app bound to the live API.
- Keep the Python app **node-free to run** (`pip install` + `python -m junior_sysadmin` works
  with no toolchain), matching the README quickstart.
- Centralize the network layer so endpoint URLs live in exactly one place.
- Add two safety features the mock omits: confirm dialogs for destructive actions, and
  surfacing of per-VM bulk-power failures.
- Real loading / empty / error states throughout (the mock was instant; real fetches are not).

### Non-goals (deferred or out of scope)
- ⌘K command palette, global keyboard shortcuts, console desktop-window frame.
- **Any** backend change: no new endpoints, no response-shape changes. The `PATCH` edit
  endpoints and snapshot routes already exist; we consume them.
- A URL router / deep-linkable views (navigation stays internal view state).
- Multi-user / auth concerns (the tool remains single-operator, loopback-only).

---

## 3. Decisions (and rationale)

| Decision | Choice | Why |
|---|---|---|
| Front-end stack | **React + Vite + TypeScript** | Ports the prototype's components ~directly; build step is acceptable; TS catches the exact field-shape mismatches we just fixed. |
| Data fetching / state | **Hand-rolled `useLab` store** (no TanStack) | The ported views already consume the prototype's `useLab()` contract verbatim; backing it with real fetch+polling means the views change almost not at all, with zero new deps. |
| Build output | **Committed into `junior_sysadmin/static/`** | Keeps the Python app node-free to run. Dev uses the Vite dev server; `npm run build` regenerates the committed bundle. |
| Console transport | **Keep the vendored VNC multiplexer** (WebSocket) | It already works; the redesign only restyles the surrounding chrome. |
| Fonts | **Self-host IBM Plex Sans + Mono** | Removes the Google Fonts CDN dependency; the tool may run offline on a localhost host. |

---

## 4. Architecture

```
views/components   →   store/useLab   →   api/client.ts   →   fetch → FastAPI (/api/...)
 (declarative:          (active project     (one typed fn
  read L.lab.*,          load, 3s poll,       per endpoint;
  call L.power()…)       mutations→refetch)   only place a URL appears)
```

- **SPA:** one HTML page (`/` serves the built `index.html`); React owns the viewport;
  views are swapped by internal state, no reloads, no URL routes.
- **API-backed everywhere, but funneled:** every list and mutation is an HTTP call, but views
  never call `fetch` directly — they read `L.lab.*` and call `L.<action>(...)`. The store does
  the fetching/polling; `api/client.ts` is the only module that names an endpoint.
- **Source of truth:** the server. Only `theme` and the active project `slug` persist to
  localStorage. `running` is never stored — it is reconciled by polling.
- **Two non-REST exceptions:** the **Console** uses a WebSocket (live JPEG-over-WS + input);
  **thumbnails** are screenshot images refreshed on the poll tick.

---

## 5. Repo layout

```
web/                         ← new: Vite + React + TS source
  index.html  vite.config.ts  tsconfig.json  package.json
  src/
    main.tsx  App.tsx
    ui/        tokens.ts; Btn, IconBtn, StatusBadge, Tag, Field, Segmented, Spinner, icons   (← app-ui.jsx)
               + ConfirmDialog, Toast  (new: the two v1 safety surfaces)
    shell/     Sidebar, ProjectSwitcher, TopBar                                              (← app-shell.jsx)
    views/     ControlPanel, Goldens, Slots, Management, Console, Events                     (← app-views*.jsx)
    api/       client.ts (typed fetch wrappers), types.ts (Golden/Slot/Mgmt/Snapshot/Event/Vm)
    store/     useLab.ts  (real store: load + poll + mutations; same contract as the mock)
    console/   VncConsole.tsx  (React wrapper around the vendored multiplexer)
    vendor/    vnc-viewer.js   (moved from static/, bundled — source unchanged)
    assets/fonts/  IBM Plex Sans + Mono (woff2, weights 400/500/600/700)
junior_sysadmin/static/      ← Vite build output (committed): index.html + assets/*
```

Not ported: the prototype's `shared.jsx` (`FakeScreen`) and `app-store.jsx` (the mock store) —
replaced by real screenshots/VNC and the real store.

---

## 6. Build & serve

- Vite config: `base: '/static/'`, `build.outDir: '../junior_sysadmin/static'`,
  `emptyOutDir: true`. Built `index.html` references hashed `/static/assets/*` files.
- **FastAPI is unchanged**: `GET /` returns `static/index.html`; `/static` is mounted for
  assets. No SPA-fallback route is needed (no URL routes).
- **Dev workflow:** `npm run dev` (Vite on :5173) with a single proxy rule —
  `/api` → `http://127.0.0.1:8765`, `ws: true`. That one rule covers REST, the console
  WebSocket, and screenshots (all live under `/api/.../console/...`). Run the Python backend
  separately during dev.
- **Cutover:** delete the old `static/app.js`, `static/index.html`, `static/style.css`;
  `vnc-viewer.js` moves into `web/src/vendor/` and is bundled (the standalone static copy is
  removed). The build output then occupies `static/`.

---

## 7. Data layer & types

### `api/types.ts`
Types for the **reconciled** real shapes (these match the corrected prototype, app is
authoritative):
- `Golden { id, name, os, state:"draft"|"ready", running, size, session?:{vnc_port} }`
- `Slot { id, name, hostname, golden_id, state:"empty"|"deployed", identity:{mac, role?},
  running, session? }` — **no `ip`**; the bound golden name is resolved client-side from
  `golden_id`.
- `Mgmt { id, name, external_nic:{mode:"user"}|null, hardware:{ram_mb,cpu}, cd:string|null,
  current_parent:string|null, snapshots: Snapshot[], running, session? }` — **no role/ip**.
- `Snapshot { id, label, description, parent:string|null, protected }`.
- `Event { id, severity, timestamp, operation, message, status, target_type, target_id,
  affected_artifacts, preserved_artifacts, remediation, correlation_id }` (the table shows a
  subset; the full record is available).
- `Vm { kind:"golden"|"slot"|"management", id, name, state, running, vnc_port? }` — note
  `GET /vms` returns **only draft goldens** (sealed goldens are not VMs server-side).

### `api/client.ts`
One typed function per endpoint, mirroring today's `app.js` `*Api` objects. Full surface
(all under `/api`):

```
projects:   list, create{name}, remove(slug), events(slug)
goldens:    list, get, create{name,install_iso,disk_size_gb}, start, stop{force},
            finalize{confirm_generalized}, clone{name}, remove
slots:      list, get, create{name,hostname,golden_id,role?},
            edit(PATCH){hostname?,role?,launch_config?,answer_media?},
            deploy, undeploy, start, stop{force}, reset, remove
managements:list, get, create{name,install_iso?,disk_size_gb,ram_mb,cpu,external_nic?},
            edit(PATCH){external_nic?,cd?,hardware?}, start, stop{force}, remove
snapshots:  create{label,description?}, restore, protect(PATCH){protected}, remove
control:    vms(list), power{action, vms:[{id,kind}]}  → {results:[{id,ok,error?}]}
console:    screenshot URL builder; VNCViewer basePath builder
```

The client throws a typed `ApiError` (status + message) on non-2xx so the store can surface
failures.

### `store/useLab.ts`
Exposes the **same `L` interface the ported views already use** (`L.lab.goldens`,
`L.selected`, `L.power(action, uids)`, `L.slotEdit(id, {...})`, `L.snapCreate(...)`, etc.).

**Field naming:** the API uses `snake_case` (`external_nic`, `current_parent`, `golden_id`)
while the ported views read the prototype's `camelCase`/flattened names (`externalNic`,
`currentParent`, `golden`, `host`, `mac`). The store is the single place that **normalizes**
API responses into the view contract (and back, for request bodies) — views and `api/client.ts`
never deal with the other side's naming.

Behavior:
- On project select / mount: load that project's goldens, slots, managements, vms, events.
- **Poll every 3 s** to reconcile `running` and pick up state changes.
- Each mutation calls its endpoint, then refetches the affected lists (or all panels).
- Power actions set an **optimistic transient label** (spinner over the thumbnail) that the
  next poll settles to the real running/stopped/paused state.
- Persist only `theme` + `activeSlug` to localStorage.
- Hold `loading` / `error` per panel for the UI to render states off of.

---

## 8. Console / VNC

`console/VncConsole.tsx` mounts a container `div` and, on mount, instantiates the vendored
`VNCViewer` with basePath `/api/projects/{slug}/{kind}/{id}/console`; it disposes the viewer on
unmount and on VM change. Grid and inspector **thumbnails** use the screenshot endpoint
(`…/console/screenshot?t=<poll tick>`) in place of the prototype's `FakeScreen`. The vendored
multiplexer source is kept verbatim — only the surrounding chrome is restyled.

---

## 9. v1 safety features

### Confirm dialogs (destructive actions)
A `ConfirmDialog` component gates the irreversible operations — **delete** (golden / slot /
mgmt / snapshot), **force off**, **slot reset** — showing the target's name and requiring an
explicit confirm. Non-destructive actions are unaffected.

### Bulk-power failure surfacing
`POST /power` returns `{results:[{id, ok, error?}]}`. The store collects any `ok:false`
entries; a lightweight `Toast`/inline strip reports `N failed: <names/errors>` instead of
assuming success. Single-VM actions surface their `ApiError` through the same Toast.

### Baseline async states
Every panel renders explicit **loading**, **empty**, and **error** states. This is not
optional — real fetches fail and lag where the mock never did.

---

## 10. Assets

- **Fonts:** self-host IBM Plex Sans + IBM Plex Mono (woff2, weights 400/500/600/700) under
  `web/src/assets/fonts/`, referenced via `@font-face`. No Google Fonts CDN.
- **Icons:** the prototype's inline SVG glyph set (`ICONS`/`SvgIcon`) ports directly.
- **Theme:** the dark/light OKLCH token swap ports directly from `tokens(theme)`; the
  `dark | light` segmented toggle persists to localStorage.
- **Reduced motion:** gate pulse/spin animations behind
  `@media (prefers-reduced-motion: no-preference)`.

---

## 11. Testing

Vitest + React Testing Library, focused (not exhaustive):
- `api/client` — each wrapper hits the right URL/method/body and parses the typed shape.
- `store/useLab` — mutation → refetch; optimistic transient settles on the next poll
  (mocked fetch + timers).
- The two safety features — confirm gating actually blocks the call until confirmed;
  partial-failure results render in the Toast.
- One backend test (pytest) that `GET /` serves the built `index.html` and asset paths resolve.

Deliberately **not** testing every view's pixels — the visual fidelity lives in the prototype.

---

## 12. Migration phases (outline for the plan)

1. **Scaffold** `web/` (Vite + React + TS); port `ui/` tokens + components; wire build →
   `static/`; confirm FastAPI serves the built shell.
2. **Data layer** — `api/types.ts`, `api/client.ts`, `store/useLab.ts` (load + poll +
   mutations), tested against mocked fetch. No views yet.
3. **Shell + Control panel** — Sidebar / ProjectSwitcher / TopBar; ControlPanel grid +
   Inspector bound to the store; `VncConsole` + screenshot thumbnails.
4. **Remaining views** — Goldens, Slots (+ edit), Management (+ snapshot tree, edit), Events.
5. **Safety** — ConfirmDialog + Toast / bulk-power failure surfacing; loading/empty/error
   states audited across panels.
6. **Cutover & polish** — self-host fonts; remove old `static/app.js`/`index.html`/`style.css`;
   update the README/run docs.

---

## 13. Open questions

None outstanding. The two recommendations (hand-rolled store, committed bundle) are accepted.
