from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from junior_sysadmin.db import connect, initialize
from junior_sysadmin.services import (
    create_golden_profile,
    create_project,
    list_events,
    list_golden_profiles,
    list_projects,
)
from junior_sysadmin.slug import slugify


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.conn = connect(self.root / "app.db")
        initialize(self.conn)

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def test_slugify_normalizes_names(self) -> None:
        self.assertEqual(slugify("WinXP Corp 01"), "winxp-corp-01")
        self.assertEqual(slugify("  "), "untitled")

    def test_create_project_creates_workspace_network_and_event(self) -> None:
        project = create_project(self.conn, name="Malware Lab", workspace_root=self.root / "workspace")

        self.assertEqual(project["slug"], "malware-lab")
        self.assertEqual(project["network_mode"], "socket-mcast")
        self.assertEqual(project["local_bind_address"], "127.0.0.1")
        for dirname in ("goldens", "builds", "overlays", "management", "identity", "run", "isos"):
            self.assertTrue((Path(project["workspace_path"]) / dirname).is_dir())

        events = list_events(self.conn)
        self.assertEqual(events[0]["operation"], "project.create")
        self.assertEqual(events[0]["affected_artifacts"], [project["workspace_path"]])

    def test_project_slugs_are_unique(self) -> None:
        first = create_project(self.conn, name="Lab", workspace_root=self.root / "workspace")
        second = create_project(self.conn, name="Lab", workspace_root=self.root / "workspace")

        self.assertEqual(first["slug"], "lab")
        self.assertEqual(second["slug"], "lab-2")
        self.assertEqual(len(list_projects(self.conn)), 2)

    def test_create_golden_profile_starts_as_editable_draft(self) -> None:
        project = create_project(self.conn, name="Lab", workspace_root=self.root / "workspace")
        profile = create_golden_profile(
            self.conn,
            project_id=project["id"],
            name="winxp_corp",
            ram_mb=768,
            cpu_count=2,
        )

        self.assertEqual(profile["slug"], "winxp-corp")
        self.assertEqual(profile["state"], "draft")
        self.assertEqual(profile["lock_state"], "editable")
        self.assertEqual(profile["ram_mb"], 768)
        self.assertEqual(profile["cpu_count"], 2)
        self.assertEqual(len(list_golden_profiles(self.conn, project["id"])), 1)
        self.assertEqual(list_events(self.conn)[0]["operation"], "golden_profile.create")


if __name__ == "__main__":
    unittest.main()
