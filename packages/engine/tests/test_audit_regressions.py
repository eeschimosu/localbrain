"""Regression tests covering security, sync, SQLite concurrency, MCP protocol, and connect audit findings."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from localbrain.config import load_config
from localbrain.connect import connect_harnesses
from localbrain.index import build_or_update_index, search_brain
from localbrain.init_brain import init_brain
from localbrain.leases import lease_task, list_tasks
from localbrain.mcp_server import LocalBrainMCPServer, propose_knowledge
from localbrain.secrets import scan_text
from localbrain.sync import init_bare_remote, sanitize_remote_url, sync_push, sync_status


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )


class TestAuditRegressions(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-audit-")
        self.base = Path(self.tmp.name)
        self.root = self.base / "vault"
        init_brain(self.root, sample=True, git_init=True)
        _git(self.root, "config", "user.name", "Test User")
        _git(self.root, "config", "user.email", "dev@example.com")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-m", "initial vault")
        self.bare = init_bare_remote(self.root, self.base / "remote.git")
        _git(self.root, "remote", "add", "origin", str(self.bare))
        _git(self.root, "push", "-u", "origin", "HEAD:main")
        self.cfg = load_config(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sync_push_blocks_untracked_dir_utf8_and_precommitted_secrets(self) -> None:
        fake_gh = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"

        # 1. Secret inside brand-new untracked directory
        new_dir = self.root / "newdir"
        new_dir.mkdir()
        (new_dir / "leak.md").write_text(f"token: {fake_gh}\n", encoding="utf-8")
        res1 = sync_push(self.cfg)
        self.assertFalse(res1.ok)
        self.assertTrue(res1.secret_findings)
        (new_dir / "leak.md").unlink()
        new_dir.rmdir()

        # 2. Secret inside non-ASCII UTF-8 filename
        utf8_file = self.root / "wiki" / "café.md"
        utf8_file.write_text(f"# Café\n{fake_gh}\n", encoding="utf-8")
        res2 = sync_push(self.cfg)
        self.assertFalse(res2.ok)
        self.assertTrue(res2.secret_findings)
        utf8_file.unlink()

        # 3. Secret already committed manually before sync push
        committed_file = self.root / "wiki" / "committed-secret.md"
        committed_file.write_text(f"Exported: {fake_gh}\n", encoding="utf-8")
        _git(self.root, "add", "wiki/committed-secret.md")
        _git(self.root, "commit", "-m", "manual commit with secret")
        res3 = sync_push(self.cfg)
        self.assertFalse(res3.ok)
        self.assertTrue(res3.secret_findings)

    def test_builtin_secret_rules_and_gitleaks_error_fail_closed(self) -> None:
        self.assertTrue(scan_text("DB_PASSWORD=Sup3rS3cretValue99\n", gitleaks_bin=None))
        self.assertTrue(scan_text('{"api_key": "AbCdEfGhIjKlMnOpQrSt"}\n', gitleaks_bin=None))
        self.assertTrue(scan_text("postgres://admin:S3cretPass99@example.com:5432/app\n", gitleaks_bin=None))
        # op:// references must remain allowed
        self.assertEqual(scan_text("DB_PASSWORD=op://vault/postgres/password\n", gitleaks_bin=None), [])

        # Failing gitleaks binary must produce a gitleaks-error finding (fail closed)
        bad_gl = self.base / "fake-gitleaks"
        bad_gl.write_text("#!/bin/sh\nexit 126\n", encoding="utf-8")
        bad_gl.chmod(bad_gl.stat().st_mode | stat.S_IXUSR)
        findings = scan_text("clean note body\n", gitleaks_bin=str(bad_gl))
        self.assertTrue(any(f.rule == "gitleaks-error" for f in findings))

    def test_thin_scope_graph_health_and_remote_url_sanitization(self) -> None:
        (self.root / "private").mkdir(exist_ok=True)
        (self.root / "private" / "salary.md").write_text(
            "---\ntitle: Executive Salary Table\nstatus: active\nupdated: 2026-12-20\n---\n\nConfidential zebra figures.\n",
            encoding="utf-8",
        )
        build_or_update_index(self.cfg, rebuild=True)

        thin_srv = LocalBrainMCPServer(self.cfg, scope="thin")
        graph_resp = thin_srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 1, "method": "resources/read", "params": {"uri": "brain://graph"}}
        )
        graph_data = json.loads(graph_resp["result"]["contents"][0]["text"])
        self.assertFalse(any(n["id"].startswith("private/") for n in graph_data["nodes"]))

        health_resp = thin_srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "health", "arguments": {}}}
        )
        health_data = json.loads(health_resp["result"]["content"][0]["text"])
        self.assertIn("verdict", health_data)
        self.assertIn("counts", health_data)
        self.assertNotIn("git", health_data)

        # Remote URL credentials stripped in sync_status
        self.assertEqual(
            sanitize_remote_url("https://user:SEKRETTOK@example.com/repo.git"),
            "https://***@example.com/repo.git",
        )
        _git(self.root, "remote", "add", "credtest", "https://user:SEKRETTOK@example.com/repo.git")
        st = sync_status(self.cfg)
        self.assertNotIn("SEKRETTOK", json.dumps(st))

    def test_symlinked_notes_are_skipped_by_index_and_search(self) -> None:
        outside = self.base / "outside.md"
        outside.write_text("# Outside\nUniqueNeedleOutsideSymlink999\n", encoding="utf-8")
        os.symlink(outside, self.root / "wiki" / "ext.md")

        build_or_update_index(self.cfg, rebuild=True)
        hits, _ = search_brain(self.cfg, "UniqueNeedleOutsideSymlink999", auto_update=False)
        self.assertEqual(hits, [])

    def test_mcp_protocol_validation_notifications_and_concurrent_proposals(self) -> None:
        srv = LocalBrainMCPServer(self.cfg, scope="full")

        # Non-object / batch / invalid id / notification
        self.assertEqual(srv.handle_jsonrpc([{"jsonrpc": "2.0", "id": 1, "method": "ping"}])["error"]["code"], -32600)
        self.assertEqual(srv.handle_jsonrpc(123)["error"]["code"], -32600)
        self.assertEqual(srv.handle_jsonrpc({"jsonrpc": "2.0", "id": {"bad": 1}, "method": "ping"})["error"]["code"], -32600)
        self.assertIsNone(srv.handle_jsonrpc({"jsonrpc": "2.0", "method": "notifications/cancelled"}))

        # Schema enforcement (-32602) & unknown resource (-32002)
        bad_release = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {"name": "task_lease", "arguments": {"slug": "macos-menubar-companion", "owner": "a", "release": "false"}},
            }
        )
        self.assertEqual(bad_release["error"]["code"], -32602)

        bad_asof = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"query": "sqlite", "as_of": "yesterday"}},
            }
        )
        self.assertEqual(bad_asof["error"]["code"], -32602)

        bad_res = srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 22, "method": "resources/read", "params": {"uri": "brain://missing"}}
        )
        self.assertEqual(bad_res["error"]["code"], -32002)

        # Frontmatter injection via links & harness sanitized
        srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 23, "method": "initialize", "params": {"clientInfo": {"name": "bad\nstatus: active"}}}
        )
        self.assertNotIn("\n", srv.harness)
        prop = propose_knowledge(
            self.cfg,
            title="Parallel Proposal",
            body="Clean content",
            links=["ok", "bad\nstatus: verified"],
            harness=srv.harness,
        )
        content = (self.root / prop["path"]).read_text(encoding="utf-8")
        self.assertNotIn("\nstatus: verified\n", content)

        # Parallel identical-title proposals never overwrite each other
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = [
                pool.submit(propose_knowledge, self.cfg, title="Race Note", body=f"Body {i}")
                for i in range(10)
            ]
            paths = {f.result()["path"] for f in futs}
        self.assertEqual(len(paths), 10)

    def test_leases_naive_date_cli_ttl_and_duplicate_owner_cleanup(self) -> None:
        task_path = self.root / "memory" / "tasks" / "naive-date.md"
        task_path.write_text(
            "---\ntitle: Naive Date Task\nstatus: open\nowner: alice\nowner: old-alice\nlease_until: 2027-01-01\n---\n\nBody.\n",
            encoding="utf-8",
        )
        tasks = list_tasks(self.cfg, status="all")
        self.assertTrue(any(t.slug == "naive-date" and t.lease_active for t in tasks))

        # CLI-style lease (record_pid=False) protects against a second owner
        r1 = lease_task(self.cfg, "macos-menubar-companion", owner="alice", record_pid=False)
        self.assertTrue(r1["ok"])
        r2 = lease_task(self.cfg, "macos-menubar-companion", owner="bob", record_pid=False)
        self.assertFalse(r2["ok"])

        # Releasing naive-date by its effective owner (last line) drops ALL duplicate owner lines
        rel = lease_task(self.cfg, "naive-date", owner="old-alice", release=True, record_pid=False)
        self.assertTrue(rel["ok"])
        updated_text = task_path.read_text(encoding="utf-8")
        self.assertNotIn("owner:", updated_text)

    def test_connect_refuses_malformed_json_and_creates_backup(self) -> None:
        fake_home = self.base / "home"
        fake_home.mkdir()
        gemini_dir = fake_home / ".gemini"
        gemini_dir.mkdir()
        settings = gemini_dir / "settings.json"
        settings.write_text('{\n  // JSONC comment\n  "theme": "light"\n}\n', encoding="utf-8")

        with mock.patch("pathlib.Path.home", return_value=fake_home):
            with self.assertRaises(ValueError):
                connect_harnesses(self.cfg, target="gemini", dry_run=False)
            # Original file untouched
            self.assertIn("JSONC comment", settings.read_text(encoding="utf-8"))

            # Valid JSON gets .bak backup before update
            claude_cfg = fake_home / ".claude.json"
            claude_cfg.write_text('{"existing": true}\n', encoding="utf-8")
            res = connect_harnesses(self.cfg, target="claude", dry_run=False)
            self.assertTrue(res[0]["applied"])
            self.assertTrue((fake_home / ".claude.json.bak").is_file())
            merged = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertTrue(merged["existing"])
            self.assertIn("localbrain", merged["mcpServers"])


if __name__ == "__main__":
    unittest.main()
