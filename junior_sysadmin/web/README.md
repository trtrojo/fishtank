# Mission Control UI

React + Vite + TypeScript single-page app. Source lives in `web/src/`; the production build is committed to `../junior_sysadmin/static/` so the Python backend serves it with no Node toolchain required.

## Development

```bash
pnpm install
pnpm run dev    # Vite dev server on http://127.0.0.1:5173, proxies /api to the FastAPI backend on :8765
```

Run `python -m junior_sysadmin` in a separate terminal to provide the API. To ship UI changes, rebuild and commit the bundle:

```bash
pnpm run build  # outputs to ../junior_sysadmin/static
```

## Architecture

The network layer is centralized: `src/api/client.ts` is the only module that contains endpoint URLs. `src/store/useLab.ts` is the single Zustand store — it handles initial load, a 3-second poll, and all mutations. Views are declarative and consume the store as `L` (the lab state object).

The in-browser VNC console uses the vendored multiplexer at `src/vendor/vnc-viewer.js`, kept verbatim from upstream.
