# Mission Control UI Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the vanilla static SPA with the Mission Control React UI (Vite + TypeScript), bound to the existing REST API, with zero backend changes.

**Architecture:** A React SPA whose views are ported from `junior_sysadmin/design/prototype/`. All data flows through one typed `api/client.ts` and one `store/useLab.ts` (load + 3 s poll + mutations). Vite builds a committed bundle into `junior_sysadmin/static/`, served by the unchanged FastAPI app. The vendored VNC multiplexer is kept and wrapped in React.

**Tech Stack:** React 18, Vite 5, TypeScript 5, Vitest + React Testing Library (jsdom), existing FastAPI backend (Python 3.12).

**Reference:** Design spec at `docs/superpowers/specs/2026-06-07-mission-control-ui-integration-design.md`. Prototype source (visual + behavioral truth) at `junior_sysadmin/design/prototype/`.

---

## Key facts the engineer must know (read before starting)

- **Two kind spellings in the API.** `GET /vms` and `POST /power` use **singular** kinds:
  `golden`, `slot`, `management`. The **console & screenshot** routes use **plural**:
  `/api/projects/{slug}/goldens|slots|managements/{id}/console[...]`. The ported views use the
  prototype's view-kind where management is `"mgmt"`. The store is the single place that maps:
  `viewKind "golden"|"slot"|"mgmt"` → `powerKind "golden"|"slot"|"management"` →
  `consoleSeg "goldens"|"slots"|"managements"`.
- **Field naming.** API is `snake_case` (`external_nic`, `current_parent`, `golden_id`,
  `session.vnc_port`); the ported views read the prototype's flattened `camelCase`
  (`externalNic`, `currentParent`, `golden`, `host`, `mac`, `vnc`). The store normalizes both
  directions. Views and `api/client.ts` never see the other side's naming.
- **`running` is server-derived** — never stored; reconciled by polling every 3 s.
- **Screens are real.** The prototype's `<FakeScreen>` placeholders are replaced by a
  `<Screenshot>` component (an `<img>` from `…/console/screenshot?t=<tick>`) and, in the
  Console view, the live `VNCViewer`.
- **VNCViewer API** (from `static/vnc-viewer.js`, kept verbatim):
  `new VNCViewer(containerElOrSelector, { basePath, toolbar: true })` auto-connects; call
  `.destroy()` to tear down. `basePath = /api/projects/{slug}/{consoleSeg}/{id}/console`.
- **Bulk power result shape:** `POST /power` → `{ results: [{ id, ok, error? }] }`.

---

## File structure

```
web/                              ← NEW Vite project root
  package.json  tsconfig.json  tsconfig.node.json  vite.config.ts  index.html
  vitest.setup.ts
  src/
    main.tsx                      app mount
    App.tsx                       theme + view switch (← prototype Junior Sysadmin.html inline script)
    styles.css                    global reset + scrollbar + @font-face
    ui/
      tokens.ts                   tokens(theme) + MONO/SANS consts        (← app-ui.jsx)
      icons.tsx                   SvgIcon + ICONS                          (← app-ui.jsx)
      components.tsx              Btn, IconBtn, StatusBadge, Tag, Field, Segmented, Spinner, statusMeta (← app-ui.jsx)
      ConfirmDialog.tsx           NEW
      Toast.tsx                   NEW
    shell/
      Sidebar.tsx ProjectSwitcher.tsx TopBar.tsx                          (← app-shell.jsx)
    views/
      ControlPanel.tsx VmCard.tsx Inspector.tsx ConsoleView.tsx          (← app-views.jsx)
      Goldens.tsx Slots.tsx Management.tsx SnapshotTree.tsx Events.tsx    (← app-views2.jsx)
      common.tsx                  RowCard, Thumb, LifecycleRail, CreateBar, EditBar, Empty, PageHeader, Screenshot
    api/
      types.ts                    NEW typed shapes (view-facing)
      client.ts                   NEW typed fetch wrappers
    store/
      useLab.ts                   NEW real store (load + poll + mutations + normalization)
      normalize.ts                NEW API→view + view→API mappers
    console/
      VncConsole.tsx              NEW React wrapper around vendored multiplexer
    vendor/
      vnc-viewer.js               moved from static/, source unchanged
      vnc-viewer.d.ts             NEW minimal type shim
    assets/fonts/                 IBM Plex Sans + Mono woff2 (400/500/600/700)
    test/
      client.test.ts store.test.ts safety.test.tsx
junior_sysadmin/static/           ← Vite build OUTPUT (committed): index.html + assets/*
tests/test_static_serving.py      NEW pytest: GET / serves built index
```

---

# Phase 1 — Scaffold & build pipeline

### Task 1: Create the Vite + TS + React project skeleton

**Files:**
- Create: `web/package.json`, `web/tsconfig.json`, `web/tsconfig.node.json`, `web/vite.config.ts`, `web/index.html`, `web/.gitignore`

- [ ] **Step 1: Create `web/package.json`**

```json
{
  "name": "junior-sysadmin-web",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview",
    "test": "vitest run"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@testing-library/jest-dom": "^6.4.6",
    "@testing-library/react": "^16.0.0",
    "@types/react": "^18.3.3",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.1",
    "jsdom": "^24.1.0",
    "typescript": "^5.5.3",
    "vite": "^5.3.3",
    "vitest": "^2.0.2"
  }
}
```

- [ ] **Step 2: Create `web/tsconfig.json`** (single config — NO project references)

> Project references (`tsc -b`) are incompatible with `noEmit` on TS 5.9.x (error TS6310:
> "Referenced project may not disable emit"). Use one non-composite tsconfig that type-checks
> `src` + `vite.config.ts`, and a plain `tsc --noEmit` in the build script (see package.json).

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "useDefineForClassFields": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "skipLibCheck": true,
    "moduleResolution": "bundler",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "noEmit": true,
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "allowJs": true
  },
  "include": ["src", "vite.config.ts"]
}
```

- [ ] **Step 3: (removed — no `tsconfig.node.json`; the single config above covers `vite.config.ts`)**

- [ ] **Step 4: Create `web/vite.config.ts`**

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Build output is committed into the Python package's static dir so the app
// runs node-free. base must match the FastAPI /static mount.
export default defineConfig({
  plugins: [react()],
  base: "/static/",
  build: {
    outDir: "../junior_sysadmin/static",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      // One rule covers REST, the console WebSocket, and screenshots.
      "/api": { target: "http://127.0.0.1:8765", changeOrigin: true, ws: true },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./vitest.setup.ts",
  },
});
```

- [ ] **Step 5: Create `web/index.html`**

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Junior Sysadmin — Mission Control</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 6: Create `web/.gitignore`**

```
node_modules
dist
*.local
```

- [ ] **Step 7: Install dependencies**

Run: `cd web && pnpm install`
Expected: `node_modules/` created, no error exit code.

- [ ] **Step 8: Commit**

```bash
git add web/package.json web/pnpm-lock.yaml web/tsconfig*.json web/vite.config.ts web/index.html web/.gitignore
git commit -m "build: scaffold Vite + React + TS web project"
```

---

### Task 2: Minimal mountable app + Vitest setup (build smoke test)

**Files:**
- Create: `web/src/main.tsx`, `web/src/App.tsx`, `web/src/styles.css`, `web/vitest.setup.ts`

- [ ] **Step 1: Create `web/vitest.setup.ts`**

```ts
import "@testing-library/jest-dom";
```

- [ ] **Step 2: Create `web/src/styles.css`** (reset + scrollbar; @font-face added in Task 17)

```css
* { box-sizing: border-box; }
html, body, #root { height: 100%; margin: 0; }
body { font-family: "IBM Plex Sans", system-ui, sans-serif; font-size: 13px; }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-thumb { background: rgba(128,140,160,.32); border-radius: 6px; }
::-webkit-scrollbar-track { background: transparent; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: .35; } }
@keyframes jrpulse { 0%,100% { opacity: .25; } 50% { opacity: .8; } }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; }
}
```

> The ported `Spinner` (Task 9) uses `animation: spin …` and status dots use `pulse …` — both
> keyframes are defined here. Confirm the prototype's spinner/dot animation-names match
> (`spin`, `pulse`); rename here if they differ.

- [ ] **Step 3: Create a placeholder `web/src/App.tsx`** (replaced in Task 16)

```tsx
export default function App() {
  return <div style={{ padding: 24 }}>Mission Control — booting…</div>;
}
```

- [ ] **Step 4: Create `web/src/main.tsx`**

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

- [ ] **Step 5: Relocate the vendored VNC viewer BEFORE the first build**

The build (Step 6) uses `emptyOutDir: true`, which **wipes `junior_sysadmin/static/`** — including
the vendored `vnc-viewer.js` and the old vanilla `app.js`/`style.css`/`index.html`. Move the
vendored viewer out first so it survives (the old vanilla files are intentionally replaced by
the React bundle from here on — this branch is cutting over to the new UI):

```bash
mkdir -p web/src/vendor
git mv junior_sysadmin/static/vnc-viewer.js web/src/vendor/vnc-viewer.js
```

(Task 10 will add the `.d.ts` shim and `VncConsole`; the file itself is moved here.)

- [ ] **Step 6: Verify the build produces the committed bundle**

Run: `cd web && pnpm run build`
Expected: PASS; `junior_sysadmin/static/` now contains `index.html` + `assets/*.js` (the old
vanilla `app.js`/`style.css` and old `index.html` are gone — replaced). The built `index.html`
references `/static/assets/…`.

- [ ] **Step 7: Verify Vitest runs**

Run: `cd web && pnpm exec vitest run`
Expected: "No test files found" — Vitest 2.x exits **1** here (no tests yet); that's fine, it
confirms the toolchain loads. From Task 5 on there are real tests that must exit 0.

- [ ] **Step 8: Commit**

`git add -A` stages the new bundle, the removed vanilla files, and the moved vendor file:

```bash
git add -A junior_sysadmin/static web/src web/vitest.setup.ts
git commit -m "build: mountable React shell + committed Vite bundle; vendor vnc-viewer"
```

Verify the commit removed `static/app.js` + `static/style.css` and added `web/src/vendor/vnc-viewer.js`:
`git show --stat HEAD | grep -E 'app.js|style.css|vnc-viewer'`.

---

### Task 3: FastAPI serves the built bundle (pytest)

**Files:**
- Test: `tests/test_static_serving.py`
- Verify only: `junior_sysadmin/app.py` (already serves `static/index.html` at `/` and mounts `/static` — no change expected)

- [ ] **Step 1: Write the failing test** — `tests/test_static_serving.py`

```python
from fastapi.testclient import TestClient

from junior_sysadmin.app import create_app
from junior_sysadmin.config import Config
from junior_sysadmin.runtime import FakeRuntime


def _client(tmp_path):
    config = Config(workspace_root=tmp_path / "ws", db_path=tmp_path / "i.db",
                    host="127.0.0.1", port=8765)
    return TestClient(create_app(config, runtime=FakeRuntime()))


def test_root_serves_built_index(tmp_path):
    res = _client(tmp_path).get("/")
    assert res.status_code == 200
    assert "<div id=\"root\"></div>" in res.text


def test_static_assets_mounted(tmp_path):
    # the built index references hashed assets under /static/assets/
    html = _client(tmp_path).get("/").text
    assert "/static/assets/" in html
```

> Note: confirm `Config` / `FakeRuntime` import paths against an existing test in `tests/`
> (e.g. `tests/test_*_routes.py`) and match their fixture style if it differs.

- [ ] **Step 2: Run to verify it passes** (the bundle from Task 2 is committed)

Run: `cd /home/trojo/fishtank/junior_sysadmin && python -m pytest tests/test_static_serving.py -q`
Expected: PASS (2 passed). If `create_app`'s signature differs, align the fixture with a sibling route test.

- [ ] **Step 3: Commit**

```bash
git add tests/test_static_serving.py
git commit -m "test: assert FastAPI serves the built Mission Control bundle"
```

---

# Phase 2 — Data layer (types, client, store) — TDD

### Task 4: View-facing types

**Files:**
- Create: `web/src/api/types.ts`

- [ ] **Step 1: Create `web/src/api/types.ts`**

```ts
// View-facing shapes (camelCase/flattened). The store normalizes the raw
// snake_case API responses into these. uid = `${ViewKind}:${id}`.
export type ViewKind = "golden" | "slot" | "mgmt";
export type Theme = "dark" | "light";

export interface Golden {
  id: string; name: string; os: string;
  state: "draft" | "ready"; running: boolean; vnc?: number; size: number;
  transition?: string | null;
}
export interface Slot {
  id: string; name: string; host: string; goldenId: string; golden: string;
  role: string | null; mac: string;
  state: "empty" | "deployed"; running: boolean; vnc?: number;
  transition?: string | null;
}
export interface Snapshot {
  id: string; label: string; description: string;
  parent: string | null; protected: boolean;
}
export interface Mgmt {
  id: string; name: string;
  externalNic: { mode: string } | null;
  hardware: { ram_mb: number; cpu: number };
  cd: string | null; currentParent: string | null;
  running: boolean; vnc?: number; snapshots: Snapshot[];
  transition?: string | null;
}
export interface LabEvent {
  id: string; sev: "info" | "warning"; ts: string; op: string; msg: string;
}
export interface Lab {
  goldens: Golden[]; slots: Slot[]; mvms: Mgmt[]; events: LabEvent[];
}
export interface PowerResult { id: string; ok: boolean; error?: string; }
```

- [ ] **Step 2: Type-check**

Run: `cd web && pnpm exec tsc --noEmit`
Expected: PASS (no errors).

- [ ] **Step 3: Commit**

```bash
git add web/src/api/types.ts
git commit -m "feat(web): view-facing API types"
```

---

### Task 5: Typed API client — projects, goldens (TDD)

**Files:**
- Create: `web/src/api/client.ts`, `web/src/test/client.test.ts`

- [ ] **Step 1: Write the failing test** — `web/src/test/client.test.ts`

```ts
import { afterEach, expect, test, vi } from "vitest";
import { api } from "../api/client";

function mockFetch(json: unknown = {}, ok = true, status = 200) {
  const spy = vi.fn(async () => ({
    ok, status,
    json: async () => json,
    text: async () => JSON.stringify(json),
  })) as unknown as typeof fetch;
  vi.stubGlobal("fetch", spy);
  return spy as unknown as ReturnType<typeof vi.fn>;
}
afterEach(() => vi.unstubAllGlobals());

test("projects.list GETs /api/projects", async () => {
  const f = mockFetch([{ slug: "a" }]);
  await api.projects.list();
  expect(f).toHaveBeenCalledWith("/api/projects", undefined);
});

test("goldens.create POSTs name/iso/disk", async () => {
  const f = mockFetch({ id: "g1" });
  await api.goldens.create("redteam", { name: "w10", install_iso: "/x.iso", disk_size_gb: 20 });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/redteam/goldens");
  expect(opts.method).toBe("POST");
  expect(JSON.parse(opts.body)).toEqual({ name: "w10", install_iso: "/x.iso", disk_size_gb: 20 });
});

test("non-2xx throws ApiError with status", async () => {
  mockFetch({ detail: "nope" }, false, 409);
  await expect(api.projects.list()).rejects.toMatchObject({ status: 409 });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd web && pnpm exec vitest run src/test/client.test.ts`
Expected: FAIL ("Cannot find module '../api/client'").

- [ ] **Step 3: Create `web/src/api/client.ts`** (projects + goldens; extended in Task 6)

```ts
export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function req<T>(url: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
const post = (url: string, body?: unknown): RequestInit =>
  ({ method: "POST", headers: { "Content-Type": "application/json" },
     body: body === undefined ? undefined : JSON.stringify(body) });
const patch = (url: string, body: unknown): RequestInit =>
  ({ method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const del: RequestInit = { method: "DELETE" };

const P = (slug: string) => `/api/projects/${slug}`;

export const api = {
  projects: {
    list: () => req<any[]>("/api/projects"),
    create: (name: string) => req("/api/projects", post("/api/projects", { name })),
    remove: (slug: string) => req(`${P(slug)}`, del),
    events: (slug: string) => req<any[]>(`${P(slug)}/events`),
  },
  goldens: {
    list: (slug: string) => req<any[]>(`${P(slug)}/goldens`),
    create: (slug: string, b: { name: string; install_iso: string; disk_size_gb: number }) =>
      req(`${P(slug)}/goldens`, post("", b)),
    start: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/start`, post("")),
    stop: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}/stop`, post("", { force: true })),
    finalize: (slug: string, id: string) =>
      req(`${P(slug)}/goldens/${id}/finalize`, post("", { confirm_generalized: true })),
    clone: (slug: string, id: string, name: string) =>
      req(`${P(slug)}/goldens/${id}/clone`, post("", { name })),
    remove: (slug: string, id: string) => req(`${P(slug)}/goldens/${id}`, del),
  },
};
```

> Note: the test asserts `fetch(url, undefined)` for GETs, so `req` passes `opts` straight
> through (GET has no second arg). `post("")`'s first arg is unused — kept for call-site
> readability; the body is what matters.

- [ ] **Step 4: Run to verify it passes**

Run: `cd web && pnpm exec vitest run src/test/client.test.ts`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add web/src/api/client.ts web/src/test/client.test.ts
git commit -m "feat(web): typed API client (projects, goldens) + tests"
```

---

### Task 6: Extend client — slots, managements, snapshots, control (TDD)

**Files:**
- Modify: `web/src/api/client.ts`
- Modify: `web/src/test/client.test.ts`

- [ ] **Step 1: Add failing tests** to `web/src/test/client.test.ts`

```ts
test("slots.edit PATCHes hostname/role", async () => {
  const f = mockFetch({ id: "s1" });
  await api.slots.edit("rt", "s1", { hostname: "WIN-A9", role: "analyst" });
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/slots/s1");
  expect(opts.method).toBe("PATCH");
  expect(JSON.parse(opts.body)).toEqual({ hostname: "WIN-A9", role: "analyst" });
});

test("power POSTs action + singular-kind vms", async () => {
  const f = mockFetch({ results: [] });
  await api.control.power("rt", "shutdown", [{ id: "m1", kind: "management" }]);
  const [url, opts] = (f as any).mock.calls[0];
  expect(url).toBe("/api/projects/rt/power");
  expect(JSON.parse(opts.body)).toEqual({ action: "shutdown", vms: [{ id: "m1", kind: "management" }] });
});

test("managements.create posts ram/cpu/external_nic", async () => {
  const f = mockFetch({ id: "m1" });
  await api.managements.create("rt", { name: "dc", disk_size_gb: 20, ram_mb: 2048, cpu: 2, external_nic: { mode: "user" } });
  const [, opts] = (f as any).mock.calls[0];
  expect(JSON.parse(opts.body)).toMatchObject({ ram_mb: 2048, cpu: 2, external_nic: { mode: "user" } });
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd web && pnpm exec vitest run src/test/client.test.ts`
Expected: FAIL ("api.slots is undefined", etc.).

- [ ] **Step 3: Extend `api` in `web/src/api/client.ts`** — add these keys to the exported `api` object

```ts
  slots: {
    list: (slug: string) => req<any[]>(`${P(slug)}/slots`),
    create: (slug: string, b: { name: string; hostname: string; golden_id: string; role?: string }) =>
      req(`${P(slug)}/slots`, post("", b)),
    edit: (slug: string, id: string, b: { hostname?: string; role?: string | null }) =>
      req(`${P(slug)}/slots/${id}`, patch("", b)),
    deploy: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/deploy`, post("")),
    undeploy: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/undeploy`, post("")),
    start: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/start`, post("")),
    stop: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/stop`, post("", { force: true })),
    reset: (slug: string, id: string) => req(`${P(slug)}/slots/${id}/reset`, post("")),
    remove: (slug: string, id: string) => req(`${P(slug)}/slots/${id}`, del),
  },
  managements: {
    list: (slug: string) => req<any[]>(`${P(slug)}/managements`),
    create: (slug: string, b: { name: string; install_iso?: string; disk_size_gb: number; ram_mb: number; cpu: number; external_nic?: { mode: string } | null }) =>
      req(`${P(slug)}/managements`, post("", b)),
    edit: (slug: string, id: string, b: { external_nic?: { mode: string } | null; cd?: string | null; hardware?: { ram_mb: number; cpu: number } }) =>
      req(`${P(slug)}/managements/${id}`, patch("", b)),
    start: (slug: string, id: string) => req(`${P(slug)}/managements/${id}/start`, post("")),
    stop: (slug: string, id: string) => req(`${P(slug)}/managements/${id}/stop`, post("", { force: true })),
    remove: (slug: string, id: string) => req(`${P(slug)}/managements/${id}`, del),
  },
  snapshots: {
    create: (slug: string, mid: string, b: { label: string; description?: string }) =>
      req(`${P(slug)}/managements/${mid}/snapshots`, post("", b)),
    restore: (slug: string, mid: string, sid: string) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}/restore`, post("")),
    protect: (slug: string, mid: string, sid: string, prot: boolean) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}`, patch("", { protected: prot })),
    remove: (slug: string, mid: string, sid: string) =>
      req(`${P(slug)}/managements/${mid}/snapshots/${sid}`, del),
  },
  control: {
    vms: (slug: string) => req<any[]>(`${P(slug)}/vms`),
    power: (slug: string, action: string, vms: { id: string; kind: string }[]) =>
      req<{ results: { id: string; ok: boolean; error?: string }[] }>(`${P(slug)}/power`, post("", { action, vms })),
  },
  // console URL helpers (no fetch — used by VncConsole / Screenshot)
  consoleBasePath: (slug: string, consoleSeg: string, id: string) =>
    `/api/projects/${slug}/${consoleSeg}/${id}/console`,
  screenshotUrl: (slug: string, consoleSeg: string, id: string, tick: number) =>
    `/api/projects/${slug}/${consoleSeg}/${id}/console/screenshot?t=${tick}`,
```

- [ ] **Step 4: Run to verify they pass**

Run: `cd web && pnpm exec vitest run src/test/client.test.ts`
Expected: PASS (6 passed).

- [ ] **Step 5: Commit**

```bash
git add web/src/api/client.ts web/src/test/client.test.ts
git commit -m "feat(web): client slots/managements/snapshots/control + console URL helpers"
```

---

### Task 7: Normalization (API ↔ view) — TDD

**Files:**
- Create: `web/src/store/normalize.ts`, append to `web/src/test/store.test.ts`

- [ ] **Step 1: Write the failing test** — `web/src/test/store.test.ts`

```ts
import { expect, test } from "vitest";
import { normGolden, normSlot, normMgmt, normEvent, kindMap } from "../store/normalize";

test("kindMap maps view → power → console segments", () => {
  expect(kindMap("mgmt")).toEqual({ power: "management", seg: "managements" });
  expect(kindMap("golden")).toEqual({ power: "golden", seg: "goldens" });
  expect(kindMap("slot")).toEqual({ power: "slot", seg: "slots" });
});

test("normSlot flattens identity.mac/role and drops ip; vnc from session", () => {
  const raw = { id: "s1", name: "a", hostname: "WIN-A1", golden_id: "g1", state: "deployed",
    identity: { mac: "52:54:00:a0:01", role: "analyst" }, running: true,
    session: { vnc_port: 5902 } };
  const s = normSlot(raw, "win10");
  expect(s).toMatchObject({ host: "WIN-A1", mac: "52:54:00:a0:01", role: "analyst",
    golden: "win10", goldenId: "g1", vnc: 5902, running: true });
  expect("ip" in s).toBe(false);
});

test("normMgmt keeps external_nic dict, hardware, current_parent, snapshots", () => {
  const raw = { id: "m1", name: "dc", external_nic: { mode: "user" },
    hardware: { ram_mb: 2048, cpu: 2 }, cd: null, current_parent: "n2",
    snapshots: [{ id: "n2", label: "x", description: "", parent: null, protected: true }],
    running: false, session: null };
  const m = normMgmt(raw);
  expect(m).toMatchObject({ externalNic: { mode: "user" }, currentParent: "n2",
    hardware: { ram_mb: 2048, cpu: 2 } });
  expect(m.snapshots[0]).toMatchObject({ protected: true });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd web && pnpm exec vitest run src/test/store.test.ts`
Expected: FAIL ("Cannot find module '../store/normalize'").

- [ ] **Step 3: Create `web/src/store/normalize.ts`**

```ts
import type { Golden, Slot, Mgmt, Snapshot, LabEvent, ViewKind } from "../api/types";

export function kindMap(k: ViewKind): { power: string; seg: string } {
  if (k === "mgmt") return { power: "management", seg: "managements" };
  if (k === "golden") return { power: "golden", seg: "goldens" };
  return { power: "slot", seg: "slots" };
}
const vncOf = (raw: any): number | undefined => raw.session?.vnc_port ?? undefined;

export function normGolden(raw: any): Golden {
  return { id: raw.id, name: raw.name, os: raw.os ?? "Windows",
    state: raw.state, running: raw.running, vnc: vncOf(raw), size: raw.size ?? raw.disk_size_gb ?? 0 };
}
export function normSlot(raw: any, goldenName: string): Slot {
  return { id: raw.id, name: raw.name, host: raw.hostname, goldenId: raw.golden_id,
    golden: goldenName, role: raw.identity?.role ?? null, mac: raw.identity?.mac ?? "",
    state: raw.state, running: raw.running, vnc: vncOf(raw) };
}
export function normSnapshot(raw: any): Snapshot {
  return { id: raw.id, label: raw.label, description: raw.description ?? "",
    parent: raw.parent ?? null, protected: !!raw.protected };
}
export function normMgmt(raw: any): Mgmt {
  return { id: raw.id, name: raw.name, externalNic: raw.external_nic ?? null,
    hardware: { ram_mb: raw.hardware?.ram_mb ?? 0, cpu: raw.hardware?.cpu ?? 0 },
    cd: raw.cd ?? null, currentParent: raw.current_parent ?? null,
    running: raw.running, vnc: vncOf(raw), snapshots: (raw.snapshots ?? []).map(normSnapshot) };
}
export function normEvent(raw: any): LabEvent {
  return { id: raw.id ?? raw.correlation_id ?? `${raw.timestamp}:${raw.operation}`,
    sev: raw.severity === "warning" ? "warning" : "info",
    ts: raw.timestamp, op: raw.operation, msg: raw.message };
}
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd web && pnpm exec vitest run src/test/store.test.ts`
Expected: PASS (3 passed).

> Note: confirm field names against the real responses by running the backend
> (`python -m junior_sysadmin`) and curling e.g. `/api/projects/<slug>/slots` and
> `/api/projects/<slug>/managements`. Adjust `normSlot`/`normMgmt` only if the live JSON
> differs from the assumptions above (it matches `models.py` `to_dict` at time of writing).

- [ ] **Step 5: Commit**

```bash
git add web/src/store/normalize.ts web/src/test/store.test.ts
git commit -m "feat(web): API↔view normalization + kind mapping"
```

---

### Task 8: The `useLab` store — load + poll + mutations (TDD)

**Files:**
- Create: `web/src/store/useLab.ts`
- Append to: `web/src/test/store.test.ts`

- [ ] **Step 1: Add failing tests** to `web/src/test/store.test.ts`

```ts
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { useLab } from "../store/useLab";
import { api } from "../api/client";

beforeEach(() => {
  vi.spyOn(api.projects, "list").mockResolvedValue([{ slug: "rt", name: "rt" }]);
  vi.spyOn(api.goldens, "list").mockResolvedValue([
    { id: "g1", name: "win10", os: "Windows 10", state: "ready", running: false },
    { id: "g2", name: "w2k", os: "Win2k", state: "draft", running: true, session: { vnc_port: 5901 } },
  ]);
  vi.spyOn(api.slots, "list").mockResolvedValue([]);
  vi.spyOn(api.managements, "list").mockResolvedValue([]);
  vi.spyOn(api.control, "vms").mockResolvedValue([]);
  vi.spyOn(api.projects, "events").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

test("loads active project's goldens with resolved golden names", async () => {
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.lab.goldens.length).toBe(2));
  expect(result.current.lab.goldens[1]).toMatchObject({ name: "w2k", vnc: 5901, running: true });
});

test("slotEdit calls api.slots.edit then refetches slots", async () => {
  const edit = vi.spyOn(api.slots, "edit").mockResolvedValue({});
  const { result } = renderHook(() => useLab());
  await waitFor(() => expect(result.current.activeSlug).toBe("rt"));
  await act(async () => { await result.current.slotEdit("s1", { hostname: "X", role: "y" }); });
  expect(edit).toHaveBeenCalledWith("rt", "s1", { hostname: "X", role: "y" });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd web && pnpm exec vitest run src/test/store.test.ts`
Expected: FAIL ("Cannot find module '../store/useLab'").

- [ ] **Step 3: Create `web/src/store/useLab.ts`**

```tsx
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import { normGolden, normSlot, normMgmt, normEvent, kindMap } from "./normalize";
import type { Lab, Theme, ViewKind } from "../api/types";

const POLL_MS = 3000;
const EMPTY: Lab = { goldens: [], slots: [], mvms: [], events: [] };
const splitUid = (uid: string) => { const [kind, id] = uid.split(":"); return { kind: kind as ViewKind, id }; };

export interface Failure { id: string; error: string; }

export function useLab() {
  const [theme, setThemeState] = useState<Theme>(
    () => (localStorage.getItem("jr.theme") as Theme) || "dark");
  const [projects, setProjects] = useState<string[]>([]);
  const [activeSlug, setActiveSlug] = useState<string>(
    () => localStorage.getItem("jr.slug") || "");
  const [lab, setLab] = useState<Lab>(EMPTY);
  const [view, setView] = useState("overview");
  const [consoleUid, setConsoleUid] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [inspectUid, setInspectUid] = useState<string | null>(null);
  const [failures, setFailures] = useState<Failure[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const transitions = useRef<Map<string, string>>(new Map());

  useEffect(() => { localStorage.setItem("jr.theme", theme); }, [theme]);
  useEffect(() => { if (activeSlug) localStorage.setItem("jr.slug", activeSlug); }, [activeSlug]);

  // bootstrap projects + pick an active slug
  useEffect(() => {
    api.projects.list().then((ps) => {
      const slugs = ps.map((p: any) => p.slug);
      setProjects(slugs);
      setActiveSlug((cur) => (cur && slugs.includes(cur) ? cur : slugs[0] ?? ""));
    }).catch((e) => setError(String(e)));
  }, []);

  // reset the loading flag whenever the active project changes
  useEffect(() => { setLoading(true); }, [activeSlug]);

  const reload = useCallback(async (slug: string) => {
    if (!slug) { setLab(EMPTY); setLoading(false); return; }
    try {
      const [gRaw, sRaw, mRaw, eRaw] = await Promise.all([
        api.goldens.list(slug), api.slots.list(slug),
        api.managements.list(slug), api.projects.events(slug),
      ]);
      const goldens = gRaw.map(normGolden);
      const nameById = new Map(goldens.map((g) => [g.id, g.name]));
      const slots = sRaw.map((r: any) => normSlot(r, nameById.get(r.golden_id) ?? "?"));
      const mvms = mRaw.map(normMgmt);
      const events = eRaw.map(normEvent);
      // re-apply optimistic transients still in flight
      const applyT = <T extends { id: string; transition?: string | null }>(arr: T[], k: ViewKind) =>
        arr.map((x) => ({ ...x, transition: transitions.current.get(`${k}:${x.id}`) ?? null }));
      setLab({ goldens: applyT(goldens, "golden"), slots: applyT(slots, "slot"),
        mvms: applyT(mvms, "mgmt"), events });
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  // load + poll the active project
  useEffect(() => {
    let alive = true;
    const tick = () => { if (alive) reload(activeSlug); };
    tick();
    const h = setInterval(tick, POLL_MS);
    return () => { alive = false; clearInterval(h); };
  }, [activeSlug, reload]);

  const findVm = useCallback((uid: string) => {
    const { kind, id } = splitUid(uid);
    const coll = kind === "golden" ? lab.goldens : kind === "slot" ? lab.slots : lab.mvms;
    return coll.find((x) => x.id === id);
  }, [lab]);

  // ---- power (optimistic transient, settled by poll) ----
  const VERBS: Record<string, string> = { start: "STARTING", shutdown: "STOPPING",
    reboot: "REBOOTING", pause: "PAUSING", resume: "RESUMING" };
  const power = useCallback(async (action: string, uids: string | string[]) => {
    const list = Array.isArray(uids) ? uids : [uids];
    if (VERBS[action]) {
      list.forEach((u) => transitions.current.set(u, VERBS[action] + "…"));
      setLab((l) => withTransitions(l, transitions.current));
    }
    const vms = list.map((u) => { const { kind, id } = splitUid(u); return { id, kind: kindMap(kind).power }; });
    try {
      const { results } = await api.control.power(activeSlug, action, vms);
      const fails = results.filter((r) => !r.ok).map((r) => ({ id: r.id, error: r.error ?? "failed" }));
      if (fails.length) setFailures(fails);
    } catch (e) {
      setFailures(list.map((u) => ({ id: splitUid(u).id, error: e instanceof ApiError ? e.message : String(e) })));
    } finally {
      // let the transient persist ~one poll then clear; poll reconciles truth
      setTimeout(() => { list.forEach((u) => transitions.current.delete(u));
        reload(activeSlug); }, action === "reboot" ? 1500 : 1050);
    }
  }, [activeSlug, reload]);

  // ---- mutation helper: run then refetch ----
  const run = useCallback(async (fn: () => Promise<unknown>) => {
    try { await fn(); } catch (e) {
      setFailures([{ id: "", error: e instanceof ApiError ? e.message : String(e) }]);
    } finally { await reload(activeSlug); }
  }, [activeSlug, reload]);

  return {
    theme, setTheme: setThemeState, activeSlug, projects, lab, error, loading, failures,
    dismissFailures: () => setFailures([]),
    switchProject: (slug: string) => { setActiveSlug(slug); setSelected([]); setInspectUid(null); setConsoleUid(null); setView("overview"); },
    view, setView, consoleUid,
    openConsole: (uid: string) => { setConsoleUid(uid); setInspectUid(uid); setView("console"); },
    closeConsole: () => { setConsoleUid(null); setView("overview"); },
    selected,
    toggleSelect: (uid: string) => setSelected((s) => s.includes(uid) ? s.filter((x) => x !== uid) : [...s, uid]),
    clearSelect: () => setSelected([]),
    inspectUid, setInspect: setInspectUid, findVm, power,
    refresh: () => reload(activeSlug),
    kindMap,
    // goldens
    goldenCreate: (b: { name: string; iso: string; size: number }) =>
      run(() => api.goldens.create(activeSlug, { name: b.name, install_iso: b.iso, disk_size_gb: Number(b.size) || 20 })),
    goldenStartBuilder: (id: string) => power("start", `golden:${id}`),
    goldenFinalize: (id: string) => run(() => api.goldens.finalize(activeSlug, id)),
    goldenClone: (id: string, name: string) => run(() => api.goldens.clone(activeSlug, id, name)),
    goldenDelete: (id: string) => run(() => api.goldens.remove(activeSlug, id)),
    // slots
    slotCreate: (b: { name: string; hostname: string; goldenId: string; role?: string }) =>
      run(() => api.slots.create(activeSlug, { name: b.name, hostname: b.hostname, golden_id: b.goldenId, role: b.role || undefined })),
    slotEdit: (id: string, b: { hostname?: string; role?: string | null }) => run(() => api.slots.edit(activeSlug, id, b)),
    slotDeploy: (id: string) => run(() => api.slots.deploy(activeSlug, id)),
    slotUndeploy: (id: string) => run(() => api.slots.undeploy(activeSlug, id)),
    slotReset: (id: string) => run(() => api.slots.reset(activeSlug, id)),
    slotStart: (id: string) => power("start", `slot:${id}`),
    slotStop: (id: string) => power("shutdown", `slot:${id}`),
    slotDelete: (id: string) => run(() => api.slots.remove(activeSlug, id)),
    // management
    mvmCreate: (b: { name: string; iso?: string; size: number; ram: number; cpu: number; nat: boolean }) =>
      run(() => api.managements.create(activeSlug, { name: b.name, install_iso: b.iso || undefined,
        disk_size_gb: Number(b.size) || 20, ram_mb: Number(b.ram) || 1024, cpu: Number(b.cpu) || 1,
        external_nic: b.nat ? { mode: "user" } : null })),
    mvmEdit: (id: string, b: { nat?: boolean; ram?: number; cpu?: number; cd?: string }) => run(() => {
      const body: any = {};
      if (b.nat !== undefined) body.external_nic = b.nat ? { mode: "user" } : null;
      if (b.ram != null || b.cpu != null) body.hardware = { ram_mb: Number(b.ram), cpu: Number(b.cpu) };
      if (b.cd !== undefined) body.cd = b.cd || null;
      return api.managements.edit(activeSlug, id, body);
    }),
    mvmStart: (id: string) => power("start", `mgmt:${id}`),
    mvmStop: (id: string) => power("shutdown", `mgmt:${id}`),
    mvmDelete: (id: string) => run(() => api.managements.remove(activeSlug, id)),
    snapCreate: (mid: string, label: string, description = "") => run(() => api.snapshots.create(activeSlug, mid, { label, description })),
    snapRestore: (mid: string, sid: string) => run(() => api.snapshots.restore(activeSlug, mid, sid)),
    snapProtect: (mid: string, sid: string, prot: boolean) => run(() => api.snapshots.protect(activeSlug, mid, sid, prot)),
    snapDelete: (mid: string, sid: string) => run(() => api.snapshots.remove(activeSlug, mid, sid)),
  };
}

function withTransitions(l: Lab, t: Map<string, string>): Lab {
  const map = <T extends { id: string; transition?: string | null }>(arr: T[], k: string) =>
    arr.map((x) => ({ ...x, transition: t.get(`${k}:${x.id}`) ?? x.transition ?? null }));
  return { ...l, goldens: map(l.goldens, "golden"), slots: map(l.slots, "slot"), mvms: map(l.mvms, "mgmt") };
}

export type LabStore = ReturnType<typeof useLab>;
```

- [ ] **Step 4: Run to verify it passes**

Run: `cd web && pnpm exec vitest run src/test/store.test.ts`
Expected: PASS (5 passed). Type-check: `pnpm exec tsc --noEmit` → PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/store/useLab.ts web/src/test/store.test.ts
git commit -m "feat(web): useLab store — load, 3s poll, mutations, optimistic power"
```

---

# Phase 3 — UI atoms, shell, control panel, console

### Task 9: Port UI atoms (tokens, icons, components)

**Files:**
- Create: `web/src/ui/tokens.ts`, `web/src/ui/icons.tsx`, `web/src/ui/components.tsx`
- Source: `junior_sysadmin/design/prototype/app-ui.jsx`

- [ ] **Step 1: Port `tokens(theme)` + `MONO`/`SANS` → `web/src/ui/tokens.ts`**

Copy the `tokens` function and the `MONO`/`SANS` font-family constants from `app-ui.jsx`
verbatim. Add types and exports:

```ts
import type { Theme } from "../api/types";
export const MONO = "'IBM Plex Mono', monospace";
export const SANS = "'IBM Plex Sans', system-ui, sans-serif";
export type Tokens = ReturnType<typeof tokens>;
export function tokens(theme: Theme) {
  const dark = theme === "dark";
  return { dark, /* …paste every token from app-ui.jsx tokens()… */ } as const;
}
```

Paste the full dark/light token object bodies from `app-ui.jsx`. Keep the `dark` boolean
(used by `ConsoleView`/`SnapshotTree`).

- [ ] **Step 2: Port `SvgIcon` + `ICONS` → `web/src/ui/icons.tsx`**

Copy `ICONS` (path data) and `SvgIcon` from `app-ui.jsx`. Type the props:

```tsx
export function SvgIcon({ name, size = 16, color = "currentColor", sw = 1.5 }:
  { name: string; size?: number; color?: string; sw?: number }) { /* …body from app-ui.jsx… */ }
```

- [ ] **Step 3: Port `Btn, IconBtn, StatusBadge, Tag, Field, inputStyle, Segmented, Spinner, statusMeta` → `web/src/ui/components.tsx`**

Copy each from `app-ui.jsx`. Replace the implicit globals with imports:
`import { SvgIcon } from "./icons"; import { MONO, SANS, type Tokens } from "./tokens";`.
Type each component's props (`t: Tokens`, plus its own props). `statusMeta(vm, kind, t)` keeps
its signature. Add `type="button"` to every `<button>` in `Btn`/`IconBtn`/`Segmented` so they
never accidentally submit a form.

- [ ] **Step 4: Type-check**

Run: `cd web && pnpm exec tsc --noEmit`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/ui/tokens.ts web/src/ui/icons.tsx web/src/ui/components.tsx
git commit -m "feat(web): port UI atoms (tokens, icons, components) to TS"
```

---

### Task 10: Shared view primitives + Screenshot

**Files:**
- Create: `web/src/views/common.tsx`
- Create: `web/src/console/VncConsole.tsx`, `web/src/vendor/vnc-viewer.js` (moved), `web/src/vendor/vnc-viewer.d.ts`
- Source: `app-views.jsx` (PageHeader), `app-views2.jsx` (RowCard, Thumb, LifecycleRail, CreateBar, EditBar, Empty)

- [ ] **Step 1: Add the vendored viewer's type shim (the .js was already moved in Task 2)**

`web/src/vendor/vnc-viewer.js` is already in place (relocated in Task 2). Do **not** edit it.
The file is an IIFE that assigns `window.VNCViewer = VNCViewer` (it is **not** an ES module).
Do **not** edit it. Instead, import it for its side effect and read the global. Add a type
shim that augments `Window` — `web/src/vendor/vnc-viewer.d.ts`:

```ts
export interface VNCViewerInstance {
  connect(sessionId?: string): Promise<unknown>;
  disconnect(): void;
  destroy(): void;
}
export interface VNCViewerCtor {
  new (container: string | HTMLElement, options?: {
    basePath?: string; toolbar?: boolean; autoConnect?: boolean; reconnect?: boolean;
  }): VNCViewerInstance;
}
declare global {
  interface Window { VNCViewer: VNCViewerCtor; }
}
export {};
```

- [ ] **Step 2: Create `web/src/console/VncConsole.tsx`**

```tsx
import { useEffect, useRef } from "react";
import "../vendor/vnc-viewer.js"; // side effect: defines window.VNCViewer
import { api } from "../api/client";

export function VncConsole({ slug, consoleSeg, id }:
  { slug: string; consoleSeg: string; id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const viewer = new window.VNCViewer(ref.current, {
      basePath: api.consoleBasePath(slug, consoleSeg, id), toolbar: false,
    });
    return () => viewer.destroy();
  }, [slug, consoleSeg, id]);
  return <div ref={ref} style={{ width: "100%", height: "100%" }} />;
}
```

- [ ] **Step 3: Create `web/src/views/common.tsx`** with the ported primitives + a real `Screenshot`

Port `RowCard`, `Thumb`, `LifecycleRail`, `CreateBar`, `EditBar`, `Empty` from `app-views2.jsx`
and `PageHeader` from `app-views.jsx` (type props with `t: Tokens`). Replace every
`<window.FakeScreen .../>` usage with `<Screenshot .../>`:

```tsx
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { kindMap } from "../store/normalize";
import type { ViewKind } from "../api/types";
import type { Tokens } from "../ui/tokens";

// Live screenshot thumbnail; refreshes on a slow tick when running, else shows "off".
export function Screenshot({ slug, kind, id, running, t, dim }:
  { slug: string; kind: ViewKind; id: string; running: boolean; t: Tokens; dim?: boolean }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!running) return;
    const h = setInterval(() => setTick((n) => n + 1), 3000);
    return () => clearInterval(h);
  }, [running]);
  if (!running) {
    return <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center",
      color: t.txt3, fontFamily: "monospace", fontSize: 10, background: "#000" }}>(off)</div>;
  }
  const seg = kindMap(kind).seg;
  return <img alt="" src={api.screenshotUrl(slug, seg, id, tick)}
    style={{ position: "absolute", inset: 0, width: "100%", height: "100%",
      objectFit: "cover", filter: dim ? "brightness(.5)" : "none", background: "#000" }}
    onError={(e) => { (e.target as HTMLImageElement).style.visibility = "hidden"; }} />;
}
// …RowCard, Thumb (now wrapping Screenshot), LifecycleRail, CreateBar, EditBar, Empty,
//   PageHeader — ported from the prototype with t:Tokens props…
```

> `Thumb` and `VmCard`/`Inspector`/`ConsoleView` previously took a `kind`/`screen` string for
> `FakeScreen`. They now pass `slug`, the VM's `kind` (view kind), `id`, and `running` to
> `Screenshot`. The `slug` comes from the store (`L.activeSlug`).

- [ ] **Step 4: Type-check**

Run: `cd web && pnpm exec tsc --noEmit`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/views/common.tsx web/src/console/VncConsole.tsx web/src/vendor
git commit -m "feat(web): view primitives, live Screenshot, VncConsole wrapper"
```

---

### Task 11: Sidebar / ProjectSwitcher / TopBar

**Files:**
- Create: `web/src/shell/Sidebar.tsx`, `web/src/shell/ProjectSwitcher.tsx`, `web/src/shell/TopBar.tsx`
- Source: `junior_sysadmin/design/prototype/app-shell.jsx`

- [ ] **Step 1: Port the three components** from `app-shell.jsx`. Changes:
  - Props: `{ L, t }` where `L: LabStore`, `t: Tokens`.
  - Lab vitals "ISOLATED NETWORK" subnet/mcast: the mock read `L.meta`. The real store has no
    per-project network metadata endpoint, so render the running/stopped counts (derived from
    `L.lab`) and **omit** the subnet/mcast rows (or show "—"). Counts:
    `running = [...goldens, ...slots, ...mvms].filter(v => v.running).length`.
  - Nav counts: goldens/slots/mvms array lengths; Events has none (unchanged).
  - ProjectSwitcher lists `L.projects`, active = `L.activeSlug`, selecting calls
    `L.switchProject(slug)`. The "＋ New project…" row calls a `L`-provided create (wire to
    `api.projects.create` via a small `projectCreate` added to the store **only if** you want
    it now; otherwise keep it disabled as in the prototype). Keep disabled for v1.

- [ ] **Step 2: Type-check** — `cd web && pnpm exec tsc --noEmit` → PASS.

- [ ] **Step 3: Commit**

```bash
git add web/src/shell
git commit -m "feat(web): sidebar, project switcher, top bar"
```

---

### Task 12: Control panel + VmCard + Inspector

**Files:**
- Create: `web/src/views/ControlPanel.tsx`, `web/src/views/VmCard.tsx`, `web/src/views/Inspector.tsx`
- Source: `junior_sysadmin/design/prototype/app-views.jsx`

- [ ] **Step 1: Port `allVmsOf`, `mgmtSub`, `cardMeta`, `ControlPanelView`, `VmCard`, `EmptyInspector`, `Inspector`** from `app-views.jsx`. Changes:
  - `allVmsOf(lab)` already filters goldens to `state === "draft"` (matches `/vms`). Keep it,
    OR replace its source with `L`'s data — keep the prototype version reading `L.lab`.
  - `vm.kind` for management is `"mgmt"` (view kind) — unchanged from prototype.
  - Every `FakeScreen` → `Screenshot` (pass `slug={L.activeSlug} kind={vm.kind} id={vm.id} running={vm.running}`).
  - The bulk **Force off** button now routes through `ConfirmDialog` (added in Task 15) — for
    this task wire it directly to `L.power("off", sel)`; Task 15 swaps in the confirm.
  - Inspector rows already use the reconciled fields (`vm.role`, `vm.externalNic`,
    `vm.hardware`, `vm.cd`) — unchanged from the corrected prototype.
  - Export `ControlPanelView` as default of `ControlPanel.tsx`; `VmCard`/`Inspector` in their files.

- [ ] **Step 2: Type-check** — `cd web && pnpm exec tsc --noEmit` → PASS.

- [ ] **Step 3: Commit**

```bash
git add web/src/views/ControlPanel.tsx web/src/views/VmCard.tsx web/src/views/Inspector.tsx
git commit -m "feat(web): control panel grid + inspector"
```

---

### Task 13: Console view

**Files:**
- Create: `web/src/views/ConsoleView.tsx`
- Source: `app-views.jsx` `ConsoleView`

- [ ] **Step 1: Port `ConsoleView`** from `app-views.jsx`. Changes:
  - The viewport's running branch renders `<VncConsole slug={L.activeSlug} consoleSeg={L.kindMap(kind).seg} id={vm.id} />`
    inside the framed `min(78%,760px)` container instead of `FakeScreen` (drop the static pills
    or keep them as chrome). `kind = splitUid(L.consoleUid).kind`.
  - Power bar buttons call `L.power(action, L.consoleUid)`; **Force off** routed through confirm in Task 15.
  - Header VNC line: `VNC 127.0.0.1:${vm.vnc}` when running, else "not running".

- [ ] **Step 2: Type-check** — `cd web && pnpm exec tsc --noEmit` → PASS.

- [ ] **Step 3: Commit**

```bash
git add web/src/views/ConsoleView.tsx
git commit -m "feat(web): console view with live VNC"
```

---

# Phase 4 — Remaining views

### Task 14: Goldens, Slots, Management (+ SnapshotTree), Events + App wiring

**Files:**
- Create: `web/src/views/Goldens.tsx`, `web/src/views/Slots.tsx`, `web/src/views/Management.tsx`, `web/src/views/SnapshotTree.tsx`, `web/src/views/Events.tsx`
- Rewrite: `web/src/App.tsx`
- Source: `app-views2.jsx`, prototype `Junior Sysadmin.html` inline script

- [ ] **Step 1: Port `GoldensView`, `SlotsView` (+ `SlotRow`), `ManagementView` (+ `MvmRow`), `SnapshotTree`, `EventsView`** from `app-views2.jsx`. Changes:
  - Replace `FakeScreen`/`Thumb` screen kind with `Screenshot` via the ported `Thumb`
    (`Thumb` now takes `slug`, `kind`, `id`, `running`).
  - All `L.*` actions already exist in the store with matching names (`slotEdit`, `mvmEdit`,
    `snapCreate`, etc.) — no signature changes.
  - `EditBar` is imported from `views/common.tsx`.
  - Events table: the store already maps to `{sev, ts, op, msg}`; unchanged.

- [ ] **Step 2: Rewrite `web/src/App.tsx`** (port the prototype's inline mount script)

```tsx
import { useLab } from "./store/useLab";
import { tokens } from "./ui/tokens";
import { Sidebar } from "./shell/Sidebar";
import { TopBar } from "./shell/TopBar";
import ControlPanelView from "./views/ControlPanel";
import { ConsoleView } from "./views/ConsoleView";
import { GoldensView } from "./views/Goldens";
import { SlotsView } from "./views/Slots";
import { ManagementView } from "./views/Management";
import { EventsView } from "./views/Events";
import { Toast } from "./ui/Toast";

export default function App() {
  const L = useLab();
  const t = tokens(L.theme);
  const View =
    L.view === "console" ? ConsoleView :
    L.view === "goldens" ? GoldensView :
    L.view === "slots" ? SlotsView :
    L.view === "mgmt" ? ManagementView :
    L.view === "events" ? EventsView : ControlPanelView;
  return (
    <div style={{ display: "flex", height: "100vh", overflow: "hidden", background: t.app, color: t.txt }}>
      <Sidebar L={L} t={t} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <TopBar L={L} t={t} />
        {L.loading && (
          <div style={{ height: 2, background: t.accent, opacity: 0.7,
            animation: "jrpulse 1.4s ease-in-out infinite" }} aria-label="loading" />
        )}
        <View L={L} t={t} />
      </div>
      <Toast L={L} t={t} />
      {L.error && <div style={{ position: "fixed", bottom: 12, left: 12, color: t.red, fontSize: 11 }}>{L.error}</div>}
    </div>
  );
}
```

> Ensure each ported view is exported with the name used here (`GoldensView`, `SlotsView`,
> `ManagementView`, `EventsView`, `ConsoleView`; `ControlPanelView` as default of ControlPanel).
> `Toast` is created in Task 15 — add a temporary `export function Toast() { return null; }`
> placeholder now so the build passes, replaced in Task 15.

- [ ] **Step 3: Build + run the real app end-to-end**

Run (two shells):
```bash
# shell A — backend
cd /home/trojo/fishtank/junior_sysadmin && python -m junior_sysadmin
# shell B — dev server
cd web && pnpm run dev
```
Open `http://127.0.0.1:5173`. Create a project, a golden, etc. Verify lists load, the grid
shows screenshots when a VM runs, and the console connects. Expected: all six views render and
mutate against the live backend.

- [ ] **Step 4: Commit**

```bash
git add web/src/views/Goldens.tsx web/src/views/Slots.tsx web/src/views/Management.tsx web/src/views/SnapshotTree.tsx web/src/views/Events.tsx web/src/App.tsx web/src/ui/Toast.tsx
git commit -m "feat(web): goldens, slots, management, snapshot tree, events + app shell wiring"
```

---

# Phase 5 — v1 safety features (TDD)

### Task 15: ConfirmDialog + Toast (bulk-power failures)

**Files:**
- Create: `web/src/ui/ConfirmDialog.tsx`, `web/src/ui/Toast.tsx` (replace placeholder)
- Create: `web/src/test/safety.test.tsx`
- Modify: `ControlPanel.tsx`, `ConsoleView.tsx`, `Goldens.tsx`, `Slots.tsx`, `Management.tsx`, `SnapshotTree.tsx` (route destructive actions through confirm)

- [ ] **Step 1: Write failing tests** — `web/src/test/safety.test.tsx`

```tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { Toast } from "../ui/Toast";
import { tokens } from "../ui/tokens";

const t = tokens("dark");

test("ConfirmDialog calls onConfirm only after confirm click", () => {
  const onConfirm = vi.fn();
  render(<ConfirmDialog t={t} open title="Force off dc01?" onConfirm={onConfirm} onCancel={() => {}} />);
  expect(onConfirm).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("Confirm"));
  expect(onConfirm).toHaveBeenCalledOnce();
});

test("Toast renders bulk-power failures and dismisses", () => {
  const dismiss = vi.fn();
  const L = { failures: [{ id: "m1", error: "boom" }], dismissFailures: dismiss } as any;
  render(<Toast L={L} t={t} />);
  expect(screen.getByText(/boom/)).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText("dismiss"));
  expect(dismiss).toHaveBeenCalledOnce();
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd web && pnpm exec vitest run src/test/safety.test.tsx`
Expected: FAIL (modules not found).

- [ ] **Step 3: Create `web/src/ui/ConfirmDialog.tsx`**

```tsx
import { Btn } from "./components";
import type { Tokens } from "./tokens";

export function ConfirmDialog({ t, open, title, body, onConfirm, onCancel }:
  { t: Tokens; open: boolean; title: string; body?: string; onConfirm: () => void; onCancel: () => void }) {
  if (!open) return null;
  return (
    <div onClick={onCancel} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.5)",
      display: "grid", placeItems: "center", zIndex: 50 }}>
      <div onClick={(e) => e.stopPropagation()} style={{ background: t.panel, border: `1px solid ${t.line}`,
        borderRadius: 10, padding: 18, width: 360, boxShadow: t.shadow }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: t.txt, marginBottom: 6 }}>{title}</div>
        {body && <div style={{ fontSize: 11.5, color: t.txt3, marginBottom: 12 }}>{body}</div>}
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 8 }}>
          <Btn t={t} size="sm" variant="subtle" onClick={onCancel}>Cancel</Btn>
          <Btn t={t} size="sm" variant="danger" onClick={onConfirm}>Confirm</Btn>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Replace `web/src/ui/Toast.tsx`**

```tsx
import { SvgIcon } from "./icons";
import type { Tokens } from "./tokens";
import type { LabStore } from "../store/useLab";

export function Toast({ L, t }: { L: Pick<LabStore, "failures" | "dismissFailures">; t: Tokens }) {
  if (!L.failures.length) return null;
  return (
    <div style={{ position: "fixed", bottom: 16, right: 16, zIndex: 60, background: t.panel,
      border: `1px solid ${t.red}`, borderRadius: 8, padding: "10px 12px", maxWidth: 360, boxShadow: t.shadow }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ fontSize: 12, fontWeight: 600, color: t.red, flex: 1 }}>
          {L.failures.length} action{L.failures.length > 1 ? "s" : ""} failed
        </span>
        <button aria-label="dismiss" onClick={L.dismissFailures} type="button"
          style={{ background: "none", border: "none", cursor: "pointer", color: t.txt3 }}>
          <SvgIcon name="x" size={12} color={t.txt3} />
        </button>
      </div>
      <ul style={{ margin: "6px 0 0", padding: 0, listStyle: "none" }}>
        {L.failures.map((f, i) => (
          <li key={i} style={{ fontFamily: "monospace", fontSize: 10.5, color: t.txt2 }}>
            {f.id ? `${f.id}: ` : ""}{f.error}
          </li>
        ))}
      </ul>
    </div>
  );
}
```

- [ ] **Step 5: Run to verify it passes**

Run: `cd web && pnpm exec vitest run src/test/safety.test.tsx`
Expected: PASS (2 passed).

- [ ] **Step 6: Route destructive actions through `ConfirmDialog`**

In each view that triggers an irreversible op, add local confirm state and gate the call.
Pattern (apply in `VmCard`/`ControlPanel` bulk Force off, `ConsoleView` Force off,
`Goldens` delete, `Slots` delete + reset, `Management` delete, `SnapshotTree` delete):

```tsx
const [confirm, setConfirm] = useState<null | { title: string; run: () => void }>(null);
// …trigger:
onClick={() => setConfirm({ title: `Force off ${vm.name}?`, run: () => L.power("off", uid) })}
// …render once per view:
<ConfirmDialog t={t} open={!!confirm} title={confirm?.title ?? ""}
  onCancel={() => setConfirm(null)}
  onConfirm={() => { confirm?.run(); setConfirm(null); }} />
```

- [ ] **Step 7: Type-check + full web test run**

Run: `cd web && pnpm exec tsc --noEmit && pnpm exec vitest run`
Expected: PASS (all suites).

- [ ] **Step 8: Commit**

```bash
git add web/src/ui/ConfirmDialog.tsx web/src/ui/Toast.tsx web/src/test/safety.test.tsx web/src/views
git commit -m "feat(web): confirm dialogs for destructive ops + bulk-power failure toast"
```

---

# Phase 6 — Fonts, cutover, docs

### Task 16: Self-host IBM Plex fonts

**Files:**
- Create: `web/src/assets/fonts/*.woff2`, append `@font-face` to `web/src/styles.css`

- [ ] **Step 1: Add the woff2 files**

Download IBM Plex Sans + IBM Plex Mono weights 400/500/600/700 (woff2) into
`web/src/assets/fonts/`. Source: the IBM Plex GitHub release (OFL licensed). Name them e.g.
`IBMPlexSans-Regular.woff2`, `IBMPlexSans-Medium.woff2`, `IBMPlexSans-SemiBold.woff2`,
`IBMPlexSans-Bold.woff2`, and the matching `IBMPlexMono-*.woff2`.

> This step needs binary font files. If fetching them is out of scope for the worker, leave a
> note in the PR and keep the Google Fonts `<link>` in `index.html` as an interim — the design
> spec calls self-hosting a goal, not a launch blocker.

- [ ] **Step 2: Append `@font-face` rules to `web/src/styles.css`** (one block per weight/family)

```css
@font-face { font-family: "IBM Plex Sans"; font-weight: 400; font-display: swap;
  src: url("./assets/fonts/IBMPlexSans-Regular.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Sans"; font-weight: 500; font-display: swap;
  src: url("./assets/fonts/IBMPlexSans-Medium.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Sans"; font-weight: 600; font-display: swap;
  src: url("./assets/fonts/IBMPlexSans-SemiBold.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Sans"; font-weight: 700; font-display: swap;
  src: url("./assets/fonts/IBMPlexSans-Bold.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 400; font-display: swap;
  src: url("./assets/fonts/IBMPlexMono-Regular.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 500; font-display: swap;
  src: url("./assets/fonts/IBMPlexMono-Medium.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 600; font-display: swap;
  src: url("./assets/fonts/IBMPlexMono-SemiBold.woff2") format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 700; font-display: swap;
  src: url("./assets/fonts/IBMPlexMono-Bold.woff2") format("woff2"); }
```

- [ ] **Step 3: Build to confirm fonts are bundled/hashed**

Run: `cd web && pnpm run build`
Expected: PASS; font files appear under `junior_sysadmin/static/assets/`.

- [ ] **Step 4: Commit**

```bash
git add web/src/assets/fonts web/src/styles.css
git commit -m "feat(web): self-host IBM Plex Sans + Mono"
```

---

### Task 17: Cutover — remove the vanilla UI, ship the build, update docs

**Files:**
- Delete: `junior_sysadmin/static/app.js`, the old hand-written `static/style.css` (the built CSS lives in `assets/`)
- Build: regenerate `junior_sysadmin/static/`
- Modify: root `README.md` (web app section + dev/build instructions), add `web/README.md`

- [ ] **Step 1: Confirm the old vanilla files are already gone**

The `emptyOutDir` build in Task 2 already removed `static/app.js`, `static/style.css`, and the
old `static/index.html`, and `vnc-viewer.js` was moved to `web/src/vendor/` in Task 2. Verify
nothing vanilla lingers:

```bash
ls junior_sysadmin/static            # expect: index.html + assets/ only
git ls-files junior_sysadmin/static  # expect: index.html + assets/* only (no app.js/style.css/vnc-viewer.js)
```

If any stray vanilla file is still tracked, `git rm` it now. Otherwise nothing to remove.

- [ ] **Step 2: Rebuild the committed bundle (clean)**

Run: `cd web && pnpm run build`
Expected: `junior_sysadmin/static/` contains only `index.html` + `assets/*` (no stray vanilla files).

- [ ] **Step 3: Full backend test run**

Run: `cd /home/trojo/fishtank/junior_sysadmin && python -m pytest -q`
Expected: PASS, including `tests/test_static_serving.py`.

- [ ] **Step 4: Update `README.md`** — under "Web app features" / "Quick start", add a
  **Frontend (development)** subsection:

```markdown
### Frontend (development)

The UI is a React + TypeScript app (Vite) in `web/`. The production build is committed to
`junior_sysadmin/static/`, so running the Python app needs no Node toolchain.

To work on the UI:

    cd web
    pnpm install
    pnpm run dev        # Vite dev server on http://127.0.0.1:5173, proxies /api to :8765

Run the backend separately (`python -m junior_sysadmin`). To ship UI changes, rebuild the
committed bundle and commit it:

    cd web && pnpm run build   # outputs to ../junior_sysadmin/static
```

- [ ] **Step 5: Add `web/README.md`** (one-paragraph orientation: source layout, that
  `pnpm run build` regenerates the committed `junior_sysadmin/static/` bundle, and that
  `api/client.ts` + `store/useLab.ts` are the only network-aware modules).

- [ ] **Step 6: Commit**

```bash
git add README.md web/README.md junior_sysadmin/static
git commit -m "feat: cut over to the Mission Control React UI"
```

---

## Final verification

- [ ] `cd web && pnpm exec tsc --noEmit && pnpm exec vitest run` → all green.
- [ ] `cd web && pnpm run build` → committed bundle regenerated, no stray vanilla files.
- [ ] `python -m pytest -q` → green, incl. static-serving test.
- [ ] Manual: `python -m junior_sysadmin`, open `http://127.0.0.1:8765` (the **committed
  build**, not the dev server). Walk all six views: create/start/stop/console/snapshot/edit;
  confirm a destructive action prompts; force a power failure (e.g. stop an already-stopped VM
  via bulk) and confirm the toast lists it.
- [ ] Delete the prototype only if desired — `junior_sysadmin/design/` is reference; leaving it
  is fine. (Out of scope for this plan.)

---

## Notes on scope & sequencing

- Tasks 1–8 produce a tested data layer with **no UI risk**; 9–14 are mechanical ports verified
  by build + a live walk-through; 15 adds the two safety features under test; 16–17 finish
  assets and cutover.
- Vendored code is moved but **never edited** — `VncConsole` imports it for its side effect and
  reads `window.VNCViewer` (Task 10).
- No backend code changes anywhere — only one new pytest and the committed static bundle.
