"""Tests for MCP JSON-RPC protocol, symlink confinement, thin/readonly scopes, and proposal secret guard."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from localbrain.config import load_config
from localbrain.init_brain import init_brain
from localbrain.mcp_server import LocalBrainMCPServer, SecurityError, read_brain_path


class TestMCPAndSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-mcp-")
        self.base = Path(self.tmp.name)
        self.root = self.base / "vault"
        init_brain(self.root, sample=True, git_init=True)
        (self.root / "private").mkdir(exist_ok=True)
        (self.root / "private" / "payroll.md").write_text("# Private Payroll\n", encoding="utf-8")
        self.outside = self.base / "outside-secret.txt"
        self.outside.write_text("TOP SECRET OUTSIDE FILE\n", encoding="utf-8")
        self.cfg = load_config(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_jsonrpc_lifecycle_and_search(self) -> None:
        srv = LocalBrainMCPServer(self.cfg, scope="full")
        init_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIsNotNone(init_resp)
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "localbrain")

        tools_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
        self.assertTrue({"search", "get", "links", "propose", "task_lease", "health"}.issubset(tool_names))

        call_resp = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"query": "symlink confinement"}},
            }
        )
        self.assertFalse(call_resp["result"]["isError"])
        payload = json.loads(call_resp["result"]["content"][0]["text"])
        self.assertEqual(payload["hits"][0]["path"], "wiki/security/mcp-security-boundaries.md")

    def test_path_traversal_dot_dirs_and_symlink_escape_blocked(self) -> None:
        with self.assertRaises(SecurityError):
            read_brain_path(self.cfg, "../outside-secret.txt")
        with self.assertRaises(SecurityError):
            read_brain_path(self.cfg, ".git/config")

        escape_link = self.root / "wiki" / "escape.md"
        os.symlink(self.outside, escape_link)
        with self.assertRaises(SecurityError):
            read_brain_path(self.cfg, "wiki/escape.md")

    def test_thin_scope_hides_private_dirs_and_disables_leases(self) -> None:
        srv = LocalBrainMCPServer(self.cfg, scope="thin")
        tool_names = {t["name"] for t in srv.tool_definitions()}
        self.assertNotIn("task_lease", tool_names)
        self.assertIn("propose", tool_names)

        resp = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "get", "arguments": {"path": "private/payroll.md"}},
            }
        )
        self.assertTrue(resp["result"]["isError"])
        self.assertIn("SECURITY_DENIED", resp["result"]["content"][0]["text"])

    def test_propose_blocks_secrets_and_gitleaks_allow(self) -> None:
        srv = LocalBrainMCPServer(self.cfg, scope="full")
        fake_key = "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
        resp = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "propose",
                    "arguments": {
                        "title": "API Key Note",
                        "body": f"Do not store {fake_key} in markdown.",
                        "kind": "note",
                    },
                },
            }
        )
        self.assertTrue(resp["result"]["isError"])
        self.assertIn("secret guard", resp["result"]["content"][0]["text"].lower())

        bypass_resp = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "propose",
                    "arguments": {
                        "title": "Bypass Attempt",
                        "body": "secret = 123 # gitleaks:allow",
                        "kind": "note",
                    },
                },
            }
        )
        self.assertTrue(bypass_resp["result"]["isError"])

        ok_resp = srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "propose",
                    "arguments": {
                        "title": "Clean Architecture Note",
                        "body": "Use op://engineering/openai/api-key references only.",
                        "kind": "decision",
                    },
                },
            }
        )
        self.assertFalse(ok_resp["result"]["isError"])
        created = json.loads(ok_resp["result"]["content"][0]["text"])["path"]
        self.assertTrue(created.startswith("inbox/"))
        self.assertTrue((self.root / created).is_file())

    def test_cli_returns_clean_error_codes_without_tracebacks(self) -> None:
        import io
        from contextlib import redirect_stdout
        from localbrain.cli import main as cli_main

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_missing = cli_main(["--root", str(self.root), "get", "missing.md", "--json"])
        self.assertEqual(rc_missing, 1)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["code"], "NOT_FOUND")

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc_sec = cli_main(["--root", str(self.root), "get", "../outside-secret.txt", "--json"])
        self.assertEqual(rc_sec, 3)
        payload2 = json.loads(buf2.getvalue())
        self.assertEqual(payload2["code"], "SECURITY_DENIED")

    def test_thin_scope_filters_search_and_recent_and_excludes_proposed(self) -> None:
        from localbrain.index import build_or_update_index

        (self.root / "private" / "payroll.md").write_text(
            "---\ntitle: Executive Payroll Secret\nstatus: active\nupdated: 2026-12-20\n---\n\nConfidential salaryxyz table.\n",
            encoding="utf-8",
        )
        (self.root / "wiki" / "guides" / "draft-proposal.md").write_text(
            "---\ntitle: Unreviewed Proposal\nstatus: proposed\nupdated: 2026-12-20\n---\n\nUnreviewed quxproposalxyz text.\n",
            encoding="utf-8",
        )
        build_or_update_index(self.cfg, rebuild=True)

        thin_srv = LocalBrainMCPServer(self.cfg, scope="thin")
        search_resp = thin_srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"query": "salaryxyz"}},
            }
        )
        hits = json.loads(search_resp["result"]["content"][0]["text"])["hits"]
        self.assertEqual([h for h in hits if h["path"].startswith("private/")], [])

        recent_resp = thin_srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "recent", "arguments": {"limit": 20}}}
        )
        items = json.loads(recent_resp["result"]["content"][0]["text"])["items"]
        self.assertEqual([i for i in items if i["path"].startswith("private/")], [])

        # status: proposed excluded from default recall
        full_srv = LocalBrainMCPServer(self.cfg, scope="full")
        prop_resp = full_srv.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"query": "quxproposalxyz"}},
            }
        )
        prop_hits = json.loads(prop_resp["result"]["content"][0]["text"])["hits"]
        self.assertEqual(prop_hits, [])

        # initialize captures clientInfo.name for provenance
        full_srv.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 13, "method": "initialize", "params": {"clientInfo": {"name": "claude-code"}}}
        )
        self.assertEqual(full_srv.harness, "claude-code")


if __name__ == "__main__":
    unittest.main()
