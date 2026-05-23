# VNC Proxy

A FastAPI-based VNC proxy that lets a browser (or any HTTP client) view and
interact with multiple VNC servers through a single HTTP/WebSocket front-door.
It maintains long-lived sessions on the server, automatically reconnects when
a VNC host drops, and shows a "Connection lost — Reconnecting…" interstitial
while it tries to come back.

A few things make this more than a thin RFB bridge:

- **Predefined servers via YAML** — declare hosts up front and they appear in
  the session list at startup. If they're offline, they still show up in
  `reconnecting` state and the proxy keeps retrying in the background.
- **Three independent credentials** — separate tokens for direct API
  consumers, the browser UI, and embeddable views.
- **Multiple delivery modes** — JSON REST, raw screenshots, MJPEG video
  stream, and a binary WebSocket carrying both frames and input events.
- **Embeddable JS viewer** — drop the viewer into another page with one
  constructor call.

---

## Contents

1. [Requirements](#requirements)
2. [Installation](#installation)
3. [Quick start](#quick-start)
4. [Configuration](#configuration)
   - [Command-line flags](#command-line-flags)
   - [Environment variables](#environment-variables)
5. [Predefined servers (YAML)](#predefined-servers-yaml)
6. [Authentication](#authentication)
7. [Cross-origin embedding](#cross-origin-embedding)
8. [Web client](#web-client)
9. [Embedding the viewer](#embedding-the-viewer)
10. [REST API reference](#rest-api-reference)
11. [WebSocket protocol](#websocket-protocol)
12. [MJPEG video stream](#mjpeg-video-stream)
13. [Status model and the reconnecting overlay](#status-model-and-the-reconnecting-overlay)
14. [Project layout](#project-layout)

---

## Requirements

- Python 3.10+
- Dependencies (see `requirements.txt`):
  - `fastapi`, `uvicorn[standard]`
  - `Pillow` (used for JPEG/PNG encoding and the status overlay)
  - `PyYAML` (predefined-server config)

The VNC client itself is implemented in pure Python (`vnc_proxy/client.py`),
including a from-scratch DES implementation for VNC's password challenge, so
no `libvnc`/`vncdotool`/etc. native dependency is needed.

---

## Installation

```bash
git clone <this-repo>
cd remote-multiplexer

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Quick start

Run with no auth, no predefined servers:

```bash
./run_proxy.py
# VNC Proxy starting on http://0.0.0.0:8080
#   Web client: http://localhost:8080/
#   API docs:   http://localhost:8080/docs
```

Open <http://localhost:8080/> and use the **Connect** form to attach to a
VNC server (host, port, optional password).

A more realistic startup with auth and predefined hosts:

```bash
./run_proxy.py \
  --config vnc_servers.yaml \
  --api-key "$(openssl rand -hex 24)" \
  --web-password "my-web-pw" \
  --embed-password "my-embed-pw"
```

---

## Configuration

### Command-line flags

| Flag | Default | Description |
|---|---|---|
| `--host` | `0.0.0.0` | Bind address |
| `--port` | `8080` | HTTP port |
| `--reload` | off | Auto-reload on code changes (dev only) |
| `--config <path>` | `./vnc_servers.yaml` if present | YAML file of predefined VNC servers |
| `--api-key <value>` | unset | Credential for direct API consumers |
| `--web-password <value>` | unset | Password for the web UI at `/` |
| `--embed-password <value>` | unset | Password for the embed JS library |

### Environment variables

The CLI flags above all set the matching environment variable so the worker
process picks them up (this is necessary because `uvicorn.run()` re-imports
the app, especially under `--reload`). You can set them directly instead:

| Variable | Equivalent flag |
|---|---|
| `VNC_PROXY_CONFIG` | `--config` |
| `VNC_PROXY_API_KEY` | `--api-key` |
| `VNC_PROXY_WEB_PASSWORD` | `--web-password` |
| `VNC_PROXY_EMBED_PASSWORD` | `--embed-password` |
| `VNC_PROXY_ALLOW_PRIVATE_NETWORK` | _(no flag)_ — `1`/`true`/`yes`/`on` enables PNA opt-in |

If none of the credential variables are set, the API runs unauthenticated and
a warning is printed at startup.

---

## Predefined servers (YAML)

`vnc_servers.yaml` (or whatever you pass to `--config`) has two optional
top-level sections — `auth:` and `servers:`. The `auth:` block sets proxy
credentials (see [Authentication](#authentication)); the `servers:` list
declares VNC hosts the proxy keeps sessions open against.

Predefined servers become sessions at startup with stable IDs, so URLs
like `/sessions/workstation/ws` don't change across restarts. Hosts that
are offline at startup still appear in the session list with status
`reconnecting`; the proxy keeps retrying in the background and the
WS/MJPEG endpoints stream the interstitial overlay until they come back.

```yaml
# vnc_servers.yaml

auth:                              # optional; see Authentication
  api_key: ...
  web_password: ...
  embed_password: ...

servers:
  - id: workstation              # required; A-Z a-z 0-9 _ -, max 64 chars
    name: My Workstation         # optional; defaults to "<host>:<port>"
    host: 192.168.1.100          # required
    port: 5900                   # optional, default 5900
    password: hunter2            # optional; omit for servers using no auth
    retry_interval: 5            # optional, reconnect backoff in seconds

  - id: lab-pc
    host: lab.example.com
    password: labpass
```

Notes:

- The `id` is used as the URL path component (`/sessions/<id>/...`) and is
  validated against `^[A-Za-z0-9_-]{1,64}$`.
- Predefined sessions cannot be deleted at runtime; `DELETE /sessions/<id>`
  returns 409. Edit the YAML and restart instead.
- Ad-hoc sessions created via `POST /sessions` get auto-generated 8-char hex
  IDs; the two namespaces share `sessions` but predefined IDs are reserved.
- A copy-pasteable starter is provided as `vnc_servers.example.yaml`.

---

## Authentication

Three independent credentials, all optional. Each token is tagged with a
**label** when the server validates it (`"api"`, `"web"`, or `"embed"`),
and routes that mutate state require an operator-tier label.

Each credential can be set in any of three places, in **descending order
of precedence**:

1. The environment variable (set directly).
2. The CLI flag (which writes the same environment variable).
3. The `auth:` block in the YAML config file.

This means env/CLI always override what's in the YAML, so you can keep
production secrets out of source control while still committing a default
config.

| Credential | Label | Env / CLI | YAML key | Used by | How it's supplied to the proxy |
|---|---|---|---|---|---|
| API key | `api` | `VNC_PROXY_API_KEY` / `--api-key` | `auth.api_key` | curl, scripts, your own backend | `X-API-Key` header or `?api_key=` query |
| Web password | `web` | `VNC_PROXY_WEB_PASSWORD` / `--web-password` | `auth.web_password` | the standard web UI at `/` | prompted in the browser, stored in `localStorage` |
| Embed password | `embed` | `VNC_PROXY_EMBED_PASSWORD` / `--embed-password` | `auth.embed_password` | the JS viewer library | `new VNCViewer(..., { embedPassword: '…' })` |

### Permission tiers

| Label | What it can do |
|---|---|
| `api`, `web` | **Operator**: full access — list / read / input / **create / delete** sessions, MJPEG, WebSocket. |
| `embed` | **View tier**: read (list / info / screenshot / video), and send input (key / mouse via WS or REST). **Cannot** create or delete sessions. |

So `api` and `web` are equal in *what they can do*; they exist as separate
tokens so you can rotate them independently. `embed` is functionally
narrower — a guest watching a wall display can interact with sessions but
can't accidentally tear down your experiment by hitting `DELETE
/sessions/...`.

Mutating endpoints (`POST /sessions`, `DELETE /sessions/{id}`) return
**`403`** when called with an embed credential.

### Where each credential is accepted

The web UI's password prompt at `/` specifically rejects the api/embed
tokens — it only unlocks for `web`. (If `web_password` isn't configured,
it falls back to whichever single credential exists, so a one-credential
deployment keeps working.) The check is done with a small public endpoint:

```
GET /auth/check
X-API-Key: <user-entered-password>

200  {"label": "web", "configured": true}    ← accepted, store it
401  {"detail": "Invalid or missing credential"}
```

The header value can also ride as `?api_key=` for browser cases where
custom headers are awkward.

YAML example:

```yaml
auth:
  api_key: change-me-api-key
  web_password: change-me-web-pw
  embed_password: change-me-embed-pw
```

Unknown keys under `auth:` are rejected at startup. Any field can be
omitted; only fields that are set become valid credentials.

If **no** credential is configured anywhere, the API runs unauthenticated
(a warning prints at startup). If any one credential is configured, all
API endpoints require a valid credential.

### What's protected vs. public

Public (no credential required):

- `/` — web client HTML
- `/sample` — minimal embed example
- `/office` — the wall demo
- `/static/*` — assets used by the above
- `/auth/info` — tells clients which credentials are configured
- `/auth/check` — validates a presented credential and returns its label

Protected (any valid credential):

- `/sessions`, `/sessions/{id}` — list / read
- `/sessions/{id}/screenshot`, `/video`, `/ws` — frame delivery
- `/sessions/{id}/input/*` — input (key/mouse/click/type)
- `/health`, `/docs`, `/openapi.json`, `/redoc`

Protected (operator credential only — `api` or `web`):

- `POST /sessions` — create
- `DELETE /sessions/{id}` — destroy

Embed credentials get `403` on the operator-only endpoints.

### Passing the credential

Pick whichever fits your client:

```bash
# Header (recommended for non-browser clients)
curl -H "X-API-Key: $API_KEY" http://localhost:8080/sessions

# Query string (needed for things that can't set headers,
# e.g. <img src=...> for MJPEG, browser WebSocket)
curl "http://localhost:8080/sessions?api_key=$API_KEY"
```

The WebSocket close code on auth failure is `4401`.

### `/auth/info`

```json
GET /auth/info  -> 200
{
  "required": true,
  "api_key": true,
  "web_password": true,
  "embed_password": false
}
```

The web client uses this to choose between prompting "Password" or "API key"
and to set the storage key it caches the value under.

---

## Cross-origin embedding

CORS is open by default (`allow_origins=["*"]`) so a page on one origin
(`http://foo.local`) can drive a proxy on another (`http://bar.local:8080`)
out of the box. The library accepts a `server` option pointing at the
proxy, and the API key / embed password rides in the `X-API-Key` header
or `?api_key=` query.

### Private Network Access opt-in

Chromium-based browsers will refuse to make requests from a "less private"
address space to a "more private" one (e.g. a public-DNS-hosted page
reaching a `192.168.x.x` proxy) unless the target opts in with
`Access-Control-Allow-Private-Network: true` on the preflight.

Off by default. Enable when you need it:

```yaml
# vnc_servers.yaml
cors:
  allow_private_network: true
```

Or `VNC_PROXY_ALLOW_PRIVATE_NETWORK=1` in the environment (env wins over
YAML). The server adds the header only on preflight responses where the
browser asked for it (`Access-Control-Request-Private-Network: true`); it
isn't added unconditionally.

Pure-LAN setups where both ends are on the same network class (e.g. both
`.local` / both `192.168.x.x`) don't need this — the browser doesn't
classify it as a network-class jump.

---

## Web client

`http://localhost:8080/` is the canonical management UI. It's built on
top of the same `vnc-viewer.js` library as `/sample` — the page wires up
session management (REST), and the viewer canvas/WS/input is a
`VNCViewer` instance mounted in the main pane.

- **Left sidebar**: connect form + live session list with per-session
  status dots (green = connected, amber = reconnecting, grey = disconnected).
- **Main pane**: session name, a toolbar with **Ctrl+Alt+Del**, **Win**,
  **Alt+Tab**, and the VNC canvas. Keyboard and mouse (including wheel)
  are proxied over the WebSocket whenever the canvas has focus.
- **Auth**: on load, if any credential is configured, the page calls
  `/auth/info` and prompts for the appropriate password (label and
  `localStorage` key adapt to whichever credential is set). On a 401 it
  re-prompts. Web password preferred, falls back to API key.

---

## Embedding the viewer

`static/vnc-viewer.js` is a standalone embeddable component. It's a
**pure viewer**: it connects to an existing session, renders frames, and
proxies input. It does **not** create or delete sessions — use the REST
API or the YAML config for that. Pass the resulting session id to the
library.

By default, `VNCViewer` renders a full widget into its container:

```
┌──────────────────────────────────────────────────────────────┐
│  My Workstation                                              │  ← name row
├──────────────────────────────────────────────────────────────┤
│  [Ctrl+Alt+Del]  [Win]  [Alt+Tab]                            │  ← toolbar
├──────────────────────────────────────────────────────────────┤
│                       VNC canvas                             │
└──────────────────────────────────────────────────────────────┘
```

Both rows are baked in — embedders don't need to render their own toolbar
unless they want to. The name row auto-populates from the `meta` event,
and the buttons call the viewer's shortcut methods. To suppress the
built-in chrome and provide your own (the main page does this), pass
`toolbar: false`.

### Minimal example

```html
<div id="viewer" style="width:800px;height:600px;background:#000"></div>
<script src="http://your-proxy:8080/static/vnc-viewer.js"></script>
<script>
  const viewer = new VNCViewer('#viewer', {
    server:        'http://your-proxy:8080',
    sessionId:     'workstation',      // predefined or POST /sessions first
    embedPassword: 'my-embed-pw',      // if VNC_PROXY_EMBED_PASSWORD is set
  });

  viewer.on('meta',    info => console.log('attached:', info.name));
  viewer.on('connect', ()    => console.log('connected'));
</script>
```

That's all that's needed for a working viewer with the built-in toolbar.

### Constructor options

```js
new VNCViewer(container, {
  server:        location.origin,   // proxy base URL
  sessionId:     null,              // REQUIRED
  embedPassword: null,              // proxy embed password
  apiKey:        null,              // alias for embedPassword
  toolbar:       true,              // render the built-in control strip
                                    //   (session name + Ctrl+Alt+Del/Win/Alt+Tab).
                                    //   Set false if the host page provides its own.
  fitContainer:  true,              // scale canvas to container size
  autoConnect:   true,              // call connect() in the constructor
  viewOnly:      false,             // disable input
  reconnect:     true,              // reopen the WS if it closes
  reconnectMs:   3000,
});
```

`container` is either a CSS selector or a DOM element. The viewer fills
its container 100% width × height, so size the container with CSS.

When `autoConnect` is true, `connect()` runs in the constructor. It's
an `async` method that first does a `GET /sessions/{id}` to learn the
name / dimensions / status / server name (delivered via the `meta`
event), then opens the WebSocket. You can also call it manually:

```js
const viewer = new VNCViewer('#viewer', { sessionId: 'foo', autoConnect: false });
await viewer.connect();        // resolves to SessionInfo, throws on failure
```

### Methods

| Method | Behaviour |
|---|---|
| `viewer.sendCtrlAltDel()` | Ctrl + Alt + Delete |
| `viewer.sendWin()` (alias `sendSuper()`) | Tap Super / Windows key |
| `viewer.sendAltTab()` | Alt + Tab |
| `viewer.sendKeyCombo(names)` | Generic: press all down in order, release in reverse. Names: `'Ctrl'`, `'Alt'`, `'Shift'`, `'Win'`/`'Super'`/`'Meta'`, `'Delete'`, `'Tab'`, `'Escape'`, `'F1'`–`'F12'`, arrows, or any single character. |
| `viewer.sendKeyTap(name)` | Single key press + release using a friendly name |
| `viewer.sendKey(keysym, down)` | Raw X11 keysym event (key down by default) |
| `viewer.sendText(str)` | Type each char in `str` (ASCII) |
| `viewer.sendClick(x, y, button)` | Move, click, release at `(x, y)`. `button` ∈ `'left'`/`'middle'`/`'right'`. |
| `viewer.sendPointer(x, y, buttons)` | Raw mouse event (VNC button bitmask) |
| `viewer.focus()` | Focus the canvas so live keyboard input flows through |
| `viewer.screenshot(mime)` | Returns a `Promise<Blob>` of the current canvas |
| `viewer.connect([sessionId])` | Async. (Re)connect; pass an id to switch sessions. Resolves to the `SessionInfo`. |
| `viewer.disconnect()` | Close the WS and stop reconnecting |
| `viewer.destroy()` | Tear down DOM + timers; safe to drop the instance after |

### Events

`viewer.on(eventName, callback)` — call multiple times to register
multiple listeners; `.off(name[, fn])` removes them.

| Event | Args | Fired when |
|---|---|---|
| `meta` | `(info)` | Right after the initial `GET /sessions/{id}` returns. `info` is the `SessionInfo` shape. |
| `connect` | `()` | WebSocket opened. |
| `disconnect` | `(code, reason)` | WebSocket closed. |
| `status` | `('connected'\|'reconnecting'\|'disconnected')` | Server pushed a status change. |
| `resize` | `(w, h)` | First frame at a new resolution. |
| `frame` | `()` | Each rendered frame (useful for FPS). |
| `fps` | `(n)` | Every ~2s, smoothed FPS estimate. |
| `error` | `(err)` | Metadata fetch failed, or WS error. |

### Properties

`viewer.connected`, `viewer.serverStatus`, `viewer.width`, `viewer.height`,
`viewer.sessionId`, `viewer.sessionName`, `viewer.sessionInfo`,
`viewer.fps`, `viewer.canvas`.

The minimal demo at `/sample` shows the library in use.

---

## REST API reference

Base URL: `http://<host>:<port>`. All endpoints below are gated by the
[authentication](#authentication) layer.

### Sessions

#### `POST /sessions` — create

```json
{
  "host": "192.168.1.100",
  "port": 5900,
  "password": "hunter2",      // optional — VNC server password
  "name": "workstation",      // optional — display name
  "retry": true,              // reconnect on drop, default true
  "retry_interval": 5         // seconds between retries, default 5
}
```

Returns a `SessionInfo`. If the initial TCP/RFB handshake fails this
endpoint returns `502`. (Predefined sessions, by contrast, are started
asynchronously and never block.)

#### `GET /sessions` — list

Returns `[SessionInfo, ...]`.

#### `GET /sessions/{id}` — fetch one

Returns `SessionInfo`.

#### `DELETE /sessions/{id}`

Closes the upstream connection and removes the session. Returns `409` for
predefined sessions (those must be edited in YAML and the proxy restarted).

#### `SessionInfo` shape

```json
{
  "id": "workstation",
  "name": "My Workstation",
  "host": "192.168.1.100",
  "port": 5900,
  "width": 1920,
  "height": 1080,
  "server_name": "workstation:0",
  "status": "connected",        // connected | reconnecting | disconnected
  "created_at": "2026-05-23T01:23:45+00:00",
  "predefined": true
}
```

If the session has never successfully connected, `width`/`height` default to
`640`/`480` (the dimensions of the reconnecting overlay) so the client has
sane values for canvas sizing.

### Input

All input endpoints return `503` if the session isn't currently connected.

#### `POST /sessions/{id}/input/key`

```json
{ "keysym": 65307, "down": true }
```

Standard X11 keysyms. `down: false` for key release.

#### `POST /sessions/{id}/input/mouse`

```json
{ "x": 400, "y": 300, "buttons": 1 }
```

`buttons` is a bitmask:

| Bit | Meaning |
|---|---|
| `1` | left |
| `2` | middle |
| `4` | right |
| `8` | wheel up |
| `16` | wheel down |

#### `POST /sessions/{id}/input/click`

```json
{ "x": 400, "y": 300, "button": "left" }
```

Convenience: moves to `(x,y)`, presses, waits 50 ms, releases.
`button` is `"left"` | `"middle"` | `"right"`.

#### `POST /sessions/{id}/input/type`

```json
{ "text": "hello world" }
```

Types each character as a key press/release. ASCII only; the keysym is just
`ord(ch)`.

### Frames

#### `GET /sessions/{id}/screenshot`

Query params:

- `format` — `jpeg` (default) or `png`
- `quality` — JPEG quality 1–100 (default 75)

Returns the image bytes.

#### `GET /sessions/{id}/video`

MJPEG multipart stream. See [MJPEG video stream](#mjpeg-video-stream).

### Misc

- `GET /health` → `{"status":"ok","sessions":N,"connected":M}`
- `GET /auth/info` → see [Authentication](#authentication) (this one is
  always public)

---

## WebSocket protocol

`ws[s]://<host>:<port>/sessions/{id}/ws[?api_key=...]`

Bidirectional. The server pushes frames and status updates; the client
sends input events.

### Server → client

- **Binary** — a JPEG of the current framebuffer (when connected) or of
  the reconnecting overlay (when not).
- **Text** — JSON status update, sent whenever the session's status
  transitions:
  ```json
  {"type": "status", "status": "connected"}
  ```
  `status` is one of `connected` | `reconnecting` | `disconnected`.

While connected, frames are sent only when the server-side framebuffer
version changes (i.e. when an actual update arrived from the VNC server).
While reconnecting, the overlay is repainted every ~330 ms so its
animated dots tick.

### Client → server

JSON-encoded messages:

```jsonc
// Key event
{ "type": "key", "keysym": 65307, "down": true }

// Mouse event (move + button state)
{ "type": "mouse", "x": 400, "y": 300, "buttons": 1 }
```

Unrecognised types are silently ignored.

### Close codes

- `4004` — session not found
- `4401` — auth failed

---

## MJPEG video stream

`GET /sessions/{id}/video?quality=75&fps=15`

Returns a `multipart/x-mixed-replace; boundary=frame` stream that any
browser can drop into an `<img>`:

```html
<img src="http://localhost:8080/sessions/workstation/video?api_key=...">
```

`quality` is 1–100 (default 75). `fps` caps the frame rate (default 15,
max 60). When the upstream VNC server is offline the stream falls back to
the reconnecting overlay automatically.

This is one-way (no input), but it's the path of least resistance if you
just want a live picture in HTML/Markdown/Notion-style contexts.

---

## Status model and the reconnecting overlay

Every session has one of three statuses, mirrored from the underlying
`VNCClient`:

- **connected** — handshake complete, framebuffer is live.
- **reconnecting** — retry loop is running. Either the initial connection
  failed (predefined hosts) or a previously-connected host dropped and
  `retry` is enabled.
- **disconnected** — terminal state; nothing further is being attempted.

In the `reconnecting` state, the proxy synthesises a frame showing
"Connection lost — Reconnecting…" with an animated indicator. The same
overlay is used by:

- the WebSocket binary stream,
- the MJPEG `/video` stream,
- (implicitly) the web client, which just renders whatever it receives.

This means a freshly-started proxy that can't yet reach its YAML-declared
hosts looks exactly the same as one whose hosts have just dropped — the
viewer experience is identical and self-recovering.

---

## Project layout

```
remote-multiplexer/
├── run_proxy.py                  # CLI entry point
├── requirements.txt
├── vnc_servers.example.yaml      # sample config
└── vnc_proxy/
    ├── __init__.py
    ├── server.py                 # FastAPI app, routes, auth, YAML loader
    ├── client.py                 # RFB 3.8 client, retry loop, DES auth
    └── static/
        ├── index.html            # standard web UI
        ├── sample.html           # minimal embed example
        └── vnc-viewer.js         # embeddable viewer library
```
