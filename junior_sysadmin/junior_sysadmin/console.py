"""In-browser VNC console: one upstream RFB connection per VM, fanned out to
many viewers, plus screenshot/video/input routes.

ConsoleManager owns one VNCClient per VM id (keyed, shared, lazily connected).
The upstream connects to the VM's loopback QEMU VNC port (recorded in the M1a
run file). Loopback, no auth (v1); free-for-all input.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from .vnc.client import VNCClient


class ConsoleManager:
    def __init__(self, client_factory: Callable[[], object] = VNCClient) -> None:
        self._factory = client_factory
        self._clients: dict[str, object] = {}
        self._lock = threading.Lock()

    def get(self, vm_id: str):
        with self._lock:
            return self._clients.get(vm_id)

    def get_or_connect(self, vm_id: str, host: str, port: int):
        with self._lock:
            existing = self._clients.get(vm_id)
            if existing is not None and existing.alive:
                return existing
            if existing is not None:
                existing.disconnect()
            client = self._factory()
            client.start_with_retry(host, port)
            self._clients[vm_id] = client
            return client

    def close(self, vm_id: str) -> None:
        with self._lock:
            client = self._clients.pop(vm_id, None)
        if client is not None:
            client.disconnect()

    def close_all(self) -> None:
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
        for c in clients:
            c.disconnect()


BUTTON_MAP = {"left": 1, "middle": 2, "right": 4}


def type_string(client, text: str, delay: float = 0.01) -> None:
    """Send a string as a sequence of key press/release events (keysym=ord)."""
    for ch in text:
        keysym = ord(ch)
        client.send_key(keysym, True)
        client.send_key(keysym, False)
        if delay:
            time.sleep(delay)


def send_click(client, x: int, y: int, button: str = "left",
               delay: float = 0.05) -> None:
    """Move to (x,y), press the button, then release."""
    mask = BUTTON_MAP.get(button, 1)
    client.send_pointer(x, y, 0)
    client.send_pointer(x, y, mask)
    if delay:
        time.sleep(delay)
    client.send_pointer(x, y, 0)
