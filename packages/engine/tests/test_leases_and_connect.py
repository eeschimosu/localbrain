"""Tests for atomic task leases, health checks, and 7-harness MCP connect."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from localbrain.config import BrainConfig, load_config
from localbrain.connect import HARNESSES, build_harness_config, connect_harnesses
from localbrain.health import check_health
from localbrain.init_brain import init_brain
from localbrain.leases import lease_task, list_tasks


class TestLeasesAndConnect(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-lease-")
        self.base = Path(self.tmp.name)
        self.root = self.base / "vault"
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

    def test_connect_generates_all_seven_harnesses(self) -> None:
        specs = connect_harnesses(self.cfg, target="all", dry_run=True)
        harnesses = [s["harness"] for s in specs]
        self.assertEqual(harnesses, list(HARNESSES))
        self.assertEqual(
            harnesses,
            ["claude", "cursor", "codex", "gemini", "antigravity", "windsurf", "t3"],
        )
        for spec in specs:
            self.assertTrue(spec["dry_run"])
            self.assertFalse(spec["applied"])

    def test_connect_matches_shared_golden_fixture(self) -> None:
        fixture_path = Path(__file__).parent / "fixtures" / "harness_configs.json"
        golden = json.loads(fixture_path.read_text(encoding="utf-8"))
        cfg = BrainConfig(root=Path(golden["vault"]))

        with mock.patch(
            "localbrain.connect._resolve_mcp_command",
            return_value=(golden["command"], [], {}),
        ):
            for case in golden["cases"]:
                spec = build_harness_config(
                    cfg,
                    case["harness"],
                    scope=case["scope"],
                    readonly=case["readonly"],
                    transport=case["transport"],
                )
                rendered = (
                    spec["snippet"]
                    if spec["format"] == "toml"
                    else json.dumps(spec["snippet"], indent=2)
                )
                self.assertEqual(rendered, case["config"], f"{case['harness']} {case['variant']}")
                self.assertEqual(spec.get("serve_command"), case["serve_command"])
                if case["transport"] == "http":
                    self.assertNotIn("command", rendered)
                    self.assertTrue(spec["serve_command"])

    def test_codex_toml_apply_preserves_comments_is_idempotent_and_refuses_inline(self) -> None:
        fake_home = self.base / "home-codex"
        codex_dir = fake_home / ".codex"
        codex_dir.mkdir(parents=True)
        cfg_file = codex_dir / "config.toml"

        with mock.patch("pathlib.Path.home", return_value=fake_home):
            # 1. Create from scratch
            r1 = connect_harnesses(self.cfg, target="codex", dry_run=False)
            self.assertTrue(r1[0]["applied"])
            parsed1 = tomllib.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertIn("localbrain", parsed1["mcp_servers"])

            # 2. Preserve comments and sibling tables, and remain idempotent
            cfg_file.write_text(
                '# My Codex config\nmodel = "gpt-5"\n\n'
                '[mcp_servers.other]\ncommand = "other-mcp"\n\n'
                '[mcp_servers.localbrain]\ncommand = "old"\nargs = []\n',
                encoding="utf-8",
            )
            connect_harnesses(self.cfg, target="codex", dry_run=False, scope="thin", readonly=True)
            after_first = cfg_file.read_text(encoding="utf-8")
            self.assertIn("# My Codex config", after_first)
            parsed2 = tomllib.loads(after_first)
            self.assertEqual(parsed2["mcp_servers"]["other"]["command"], "other-mcp")
            self.assertIn("--scope", parsed2["mcp_servers"]["localbrain"]["args"])
            self.assertIn("--readonly", parsed2["mcp_servers"]["localbrain"]["args"])

            connect_harnesses(self.cfg, target="codex", dry_run=False, scope="thin", readonly=True)
            self.assertEqual(cfg_file.read_text(encoding="utf-8"), after_first)

            # 3. Refuse inline table form without touching file
            inline_src = 'mcp_servers = { localbrain = { command = "old" } }\n'
            cfg_file.write_text(inline_src, encoding="utf-8")
            with self.assertRaises(ValueError):
                connect_harnesses(self.cfg, target="codex", dry_run=False)
            self.assertEqual(cfg_file.read_text(encoding="utf-8"), inline_src)

    def test_connect_all_is_atomic_preserves_t3_keys_and_0600_backup_mode(self) -> None:
        fake_home = self.base / "home-atomic"
        (fake_home / ".gemini").mkdir(parents=True)
        # Malformed JSON in gemini should prevent ALL 7 files from being written
        (fake_home / ".gemini" / "settings.json").write_text("{broken json", encoding="utf-8")

        with mock.patch("pathlib.Path.home", return_value=fake_home):
            with self.assertRaises(ValueError):
                connect_harnesses(self.cfg, target="all", dry_run=False)
            self.assertFalse((fake_home / ".claude.json").exists())
            self.assertFalse((fake_home / ".codex" / "config.toml").exists())

            # Fix gemini, seed T3 settings with unrelated keys and 0600 perms
            (fake_home / ".gemini" / "settings.json").write_text('{"theme": "light"}\n', encoding="utf-8")
            t3_file = fake_home / ".t3" / "userdata" / "settings.json"
            t3_file.parent.mkdir(parents=True)
            t3_file.write_text('{"sidebar": "compact", "mcpServers": {"keep": {"url": "http://127.0.0.1:1"}}}\n', encoding="utf-8")
            os.chmod(t3_file, 0o600)

            res = connect_harnesses(self.cfg, target="all", dry_run=False, transport="http", scope="thin")
            self.assertEqual(len(res), 7)
            self.assertTrue(all(r["applied"] for r in res))

            t3_merged = json.loads(t3_file.read_text(encoding="utf-8"))
            self.assertEqual(t3_merged["sidebar"], "compact")
            self.assertIn("keep", t3_merged["mcpServers"])
            self.assertEqual(t3_merged["mcpServers"]["localbrain"], {"url": "http://127.0.0.1:9447/mcp"})

            bak = fake_home / ".t3" / "userdata" / "settings.json.bak"
            self.assertTrue(bak.is_file())
            self.assertEqual(stat.S_IMODE(bak.stat().st_mode), 0o600)

    def test_health_report_structure(self) -> None:
        report = check_health(self.cfg)
        self.assertIn(report["verdict"], ("OK", "WARN"))
        self.assertTrue(report["security"]["builtin_secret_guard"])
        self.assertGreaterEqual(report["stats"]["total_docs"], 10)


if __name__ == "__main__":
    unittest.main()
