"""Tests for conflict-free git sync, merge=lines 3-way driver, multi-machine push/pull, and secret guard."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from localbrain.config import load_config
from localbrain.init_brain import init_brain
from localbrain.sync import init_bare_remote, merge_lines_files, sync_pull, sync_push


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)


class TestSyncAndSecrets(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-sync-")
        self.base = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_merge_lines_drops_deleted_base_and_keeps_both_additions(self) -> None:
        base = self.base / "base.md"
        ours = self.base / "ours.md"
        theirs = self.base / "theirs.md"

        base.write_text("# Memory\n- keep-a\n- delete-me\n- keep-b\n", encoding="utf-8")
        ours.write_text("# Memory\n- keep-a\n- added-on-mac\n- keep-b\n", encoding="utf-8")
        theirs.write_text("# Memory\n- keep-a\n- delete-me\n- keep-b\n- added-on-linux\n", encoding="utf-8")

        rc = merge_lines_files(base, ours, theirs)
        self.assertEqual(rc, 0)
        merged = ours.read_text(encoding="utf-8")
        self.assertNotIn("delete-me", merged)
        self.assertIn("added-on-mac", merged)
        self.assertIn("added-on-linux", merged)
        self.assertNotIn("<<<<<<<", merged)

    def test_two_machine_sync_and_secret_push_block(self) -> None:
        machine_a = self.base / "machine-a"
        init_brain(machine_a, sample=True, git_init=True)
        _git(machine_a, "config", "user.email", "dev@example.com")
        _git(machine_a, "config", "user.name", "Dev A")
        _git(machine_a, "add", "-A")
        _git(machine_a, "commit", "-m", "initial")

        bare = init_bare_remote(machine_a, self.base / "remote.git")
        _git(machine_a, "remote", "add", "origin", str(bare))
        _git(machine_a, "push", "-u", "origin", "main")

        machine_b = self.base / "machine-b"
        subprocess.run(["git", "clone", "-q", str(bare), str(machine_b)], check=True)
        _git(machine_b, "config", "user.email", "dev@example.com")
        _git(machine_b, "config", "user.name", "Dev B")

        # Machine A writes a clean note and pushes
        (machine_a / "wiki/guides/from-a.md").write_text(
            "---\ntitle: From Machine A\nstatus: active\nupdated: 2026-12-20\n---\n\nSynced note.\n",
            encoding="utf-8",
        )
        res_a = sync_push(load_config(machine_a))
        self.assertTrue(res_a.ok, res_a.message)
        self.assertIn("origin", res_a.pushed_remotes)

        # Machine B pulls and receives it
        res_b_pull = sync_pull(load_config(machine_b))
        self.assertTrue(res_b_pull.ok, res_b_pull.message)
        self.assertTrue((machine_b / "wiki/guides/from-a.md").is_file())

        # Machine B attempts to push a leaked GitHub PAT -> MUST BE BLOCKED!
        leaked_pat = "ghp_" + "9x8y7z6w5v4u3t2s1r0q9p8o7n6m5l4k3j"
        (machine_b / "wiki/guides/oops.md").write_text(
            f"---\ntitle: Oops\n---\n\nToken: {leaked_pat}\n",
            encoding="utf-8",
        )
        res_blocked = sync_push(load_config(machine_b))
        self.assertFalse(res_blocked.ok)
        self.assertGreater(len(res_blocked.secret_findings), 0)
        self.assertIn("Blocked by secret guard", res_blocked.message)


if __name__ == "__main__":
    unittest.main()
