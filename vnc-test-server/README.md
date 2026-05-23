# vnc-test-server

A self-contained demo VNC server written in pure Python. Speaks RFB 3.8, renders a
live test pattern at a configurable resolution, echoes keystrokes and mouse
position onto the framebuffer, and optionally requires VNC password
authentication. No external dependencies — just the Python standard library.

## Requirements

- Python 3.8+

## Usage

```bash
python vnc_demo_server.py [--port 5900] [--width 1024] [--height 768] [--password secret]
```

### Options

| Flag | Default | Description |
| --- | --- | --- |
| `--port` | `5900` | Listen port |
| `--bind` | `0.0.0.0` | Bind address |
| `--width` | `1024` | Framebuffer width |
| `--height` | `768` | Framebuffer height |
| `--password` | _(none)_ | VNC password (max 8 chars) |
| `--title` | `DEMO VNC SERVER` | Title text rendered on the test pattern |

## Connecting

Use any RFB 3.8 client — TigerVNC, RealVNC, macOS Screen Sharing, Remmina, etc.
Point it at `<host>:<port>` (default `localhost:5900`).
