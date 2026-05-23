#!/usr/bin/env python3
"""Entry point for the VNC proxy server."""

import argparse
import os
import uvicorn


def main():
    ap = argparse.ArgumentParser(description="VNC Proxy Server")
    ap.add_argument("--host", default="0.0.0.0", help="bind address (default 0.0.0.0)")
    ap.add_argument("--port", type=int, default=8080, help="HTTP port (default 8080)")
    ap.add_argument("--reload", action="store_true", help="auto-reload on code changes")
    ap.add_argument(
        "--config",
        help="path to a YAML file defining predefined VNC servers "
             "(default: ./vnc_servers.yaml if it exists)",
    )
    ap.add_argument(
        "--api-key",
        help="API key for direct API consumers "
             "(or set VNC_PROXY_API_KEY).",
    )
    ap.add_argument(
        "--web-password",
        help="password the standard web view at / prompts for "
             "(or set VNC_PROXY_WEB_PASSWORD).",
    )
    ap.add_argument(
        "--embed-password",
        help="password passed to the embed JS library by host pages "
             "(or set VNC_PROXY_EMBED_PASSWORD).",
    )
    args = ap.parse_args()

    # uvicorn.run() reloads via an import string, so the app process reads
    # these from the environment rather than a closure.
    if args.config:
        os.environ["VNC_PROXY_CONFIG"] = os.path.abspath(args.config)
    if args.api_key:
        os.environ["VNC_PROXY_API_KEY"] = args.api_key
    if args.web_password:
        os.environ["VNC_PROXY_WEB_PASSWORD"] = args.web_password
    if args.embed_password:
        os.environ["VNC_PROXY_EMBED_PASSWORD"] = args.embed_password

    print(f"VNC Proxy starting on http://{args.host}:{args.port}")
    print(f"  Web client: http://localhost:{args.port}/")
    print(f"  API docs:   http://localhost:{args.port}/docs")
    uvicorn.run(
        "vnc_proxy.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
