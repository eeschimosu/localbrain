"""Tests for atomic task leases, health checks, and multi-harness MCP connect."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from localbrain.config import load_config
from localbrain.connect import connect_harnesses
from localbrain.health import check_health
from localbrain.init_brain import init_brain
from localbrain.leases import lease_task, list_tasks


class TestLeasesAndConnect(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-lease-")
        self.root = Path(self.tmp.name) / "vault"
        init_brain(self.root, sample=True, git_init=True)
        self.cfg = load_config(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_lease_acquire_conflict_renew_release(self) -> None:
        tasks = list_tasks(self.cfg)
        self.assertGreaterEqual(len(tasks), 2)

        acq = lease_task(self.cfg, "macos-menubar-companion", owner="claude-mac")
        self.assertTrue(acq["ok"])
        self.assertEqual(acq["action"], "acquired")

        # Another agent cannot steal live lease
        blocked = lease_task(self.cfg, "macos-menubar-companion", owner="codex-linux")
        self.assertFalse(blocked["ok"])

        # Same owner can renew
        renewed = lease_task(self.cfg, "macos-menubar-companion", owner="claude-mac")
        self.assertTrue(renewed["ok"])
        self.assertEqual(renewed["action"], "renewed")

        # Owner can release
        rel = lease_task(self.cfg, "macos-menubar-companion", owner="claude-mac", release=True)
        self.assertTrue(rel["ok"])
        self.assertEqual(rel["action"], "released")

    def test_connect_generates_all_five_harnesses(self) -> None:
        specs = connect_harnesses(self.cfg, target="all", dry_run=True)
        harnesses = [s["harness"] for s in specs]
        self.assertEqual(harnesses, ["claude", "cursor", "codex", "gemini", "t3"])
        for spec in specs:
            self.assertTrue(spec["dry_run"])
            self.assertFalse(spec["applied"])

    def test_health_report_structure(self) -> None:
        report = check_health(self.cfg)
        self.assertIn(report["verdict"], ("OK", "WARN"))
        self.assertTrue(report["security"]["builtin_secret_guard"])
        self.assertGreaterEqual(report["stats"]["total_docs"], 10)


if __name__ == "__main__":
    unittest.main()
