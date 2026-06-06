from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from junior_sysadmin.app import create_server
from junior_sysadmin.config import Config


class AppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.server = create_server(
            Config(
                data_dir=root / "data",
                db_path=root / "data" / "app.db",
                workspace_root=root / "workspace",
                host="127.0.0.1",
                port=0,
            )
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()
        self.tmp.cleanup()

    def test_project_and_profile_api_flow(self) -> None:
        project = self.post("/api/projects", {"name": "Lab"})["project"]
        self.assertEqual(project["slug"], "lab")

        projects = self.get("/api/projects")["projects"]
        self.assertEqual(len(projects), 1)

        profile = self.post(
            f"/api/projects/{project['id']}/profiles",
            {"name": "WinXP Corp", "ram_mb": 512, "cpu_count": 1},
        )["profile"]
        self.assertEqual(profile["state"], "draft")

        profiles = self.get(f"/api/projects/{project['id']}/profiles")["profiles"]
        self.assertEqual([item["id"] for item in profiles], [profile["id"]])

        events = self.get("/api/events")["events"]
        self.assertEqual([event["operation"] for event in events], ["golden_profile.create", "project.create"])

    def test_invalid_project_request_returns_bad_request(self) -> None:
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/api/projects", {"name": ""})
        self.assertEqual(ctx.exception.code, 400)

    def get(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def post(self, path: str, payload: dict) -> dict:
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
