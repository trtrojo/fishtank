#!/usr/bin/env python3
"""Entry point for the client manager web service."""

import argparse
import re
import sys
from pathlib import Path

import uvicorn

from client_manager.config import load_config
from client_manager.server import State, create_app


def main() -> None:
    ap = argparse.ArgumentParser(description="Client Manager")
    ap.add_argument(
        "--config",
        default="config.yaml",
        help="path to YAML config (default: ./config.yaml)",
    )
    ap.add_argument(
        "--host",
        default=None,
        help="override bind host from config",
    )
    ap.add_argument(
        "--port",
        type=int,
        default=None,
        help="override bind port from config",
    )
    ap.add_argument(
        "--reload",
        action="store_true",
        help="uvicorn auto-reload on code changes (dev only)",
    )
    args = ap.parse_args()

    config_path = Path(args.config).resolve()
    if not config_path.exists():
        print(f"config not found: {config_path}", file=sys.stderr)
        sys.exit(2)

    try:
        cfg = load_config(config_path)
    except Exception as e:
        print(f"config invalid: {e}", file=sys.stderr)
        sys.exit(2)

    m = re.match(r"^([^:]+):(\d+)$", cfg.api.bind)
    host = args.host or m.group(1)
    port = args.port or int(m.group(2))

    state = State(cfg, config_path)
    app = create_app(state)

    print(f"client-manager: serving {len(cfg.vms)} vm(s) on http://{host}:{port}")
    print(f"config: {config_path}")
    print(f"goldens: {cfg.paths.goldens}")
    print(f"events log: {cfg.events_log}")

    uvicorn.run(app, host=host, port=port, reload=args.reload)


if __name__ == "__main__":
    main()
