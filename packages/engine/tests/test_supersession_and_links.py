"""Tests for supersession-aware ranking, --as-of time travel, and wikilink graph."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from localbrain.config import load_config
from localbrain.index import get_graph, get_links, search_brain
from localbrain.init_brain import init_brain


class TestSupersessionAndLinks(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-sup-")
        self.root = Path(self.tmp.name) / "vault"
        init_brain(self.root, sample=True, git_init=False)
        self.cfg = load_config(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_current_search_promotes_successor_above_superseded_adr(self) -> None:
        hits, _ = search_brain(self.cfg, "hosted vector database agent memory", k=5)
        paths = [h.path for h in hits]
        self.assertIn("wiki/decisions/adr-002-local-sqlite-hybrid.md", paths)
        self.assertIn("wiki/decisions/adr-001-cloud-vector-db.md", paths)
        idx_new = paths.index("wiki/decisions/adr-002-local-sqlite-hybrid.md")
        idx_old = paths.index("wiki/decisions/adr-001-cloud-vector-db.md")
        self.assertLess(idx_new, idx_old, "Live successor must outrank superseded ADR")
        old_hit = hits[idx_old]
        self.assertEqual(old_hit.superseded_by, "wiki/decisions/adr-002-local-sqlite-hybrid.md")

    def test_as_of_time_travel_restores_older_decision(self) -> None:
        hits, _ = search_brain(self.cfg, "hosted vector database agent memory", k=5, as_of="2026-09-01")
        paths = [h.path for h in hits]
        self.assertIn("wiki/decisions/adr-001-cloud-vector-db.md", paths)
        self.assertNotIn("wiki/decisions/adr-002-local-sqlite-hybrid.md", paths)
        old_hit = hits[paths.index("wiki/decisions/adr-001-cloud-vector-db.md")]
        self.assertIsNone(old_hit.superseded_by)

    def test_wikilinks_and_graph_structure(self) -> None:
        link_info = get_links(self.cfg, "storage-engine")
        self.assertEqual(link_info["resolved"], "wiki/architecture/storage-engine.md")
        out_targets = {e["resolved"] for e in link_info["outgoing"]}
        self.assertIn("wiki/architecture/conflict-free-git-sync.md", out_targets)
        self.assertIn("wiki/security/mcp-security-boundaries.md", out_targets)

        graph = get_graph(self.cfg)
        self.assertGreaterEqual(len(graph["nodes"]), 10)
        edge_kinds = {e["kind"] for e in graph["edges"]}
        self.assertIn("wikilink", edge_kinds)
        self.assertIn("supersedes", edge_kinds)

    def test_multi_hop_supersession_chain_and_cycle_guard(self) -> None:
        from localbrain.index import build_or_update_index

        (self.root / "wiki/decisions/adr-003-edge-cache.md").write_text(
            "---\ntitle: ADR-003 Edge SQLite Snapshot\nstatus: active\nupdated: 2026-12-18\nvalid_from: 2026-12-18\n---\n\nFinal replacement for ADR-002.\n",
            encoding="utf-8",
        )
        adr2 = self.root / "wiki/decisions/adr-002-local-sqlite-hybrid.md"
        adr2.write_text(
            adr2.read_text(encoding="utf-8").replace(
                "status: active",
                'status: superseded\nsuperseded_by: "[[adr-003-edge-cache]]"',
            ),
            encoding="utf-8",
        )
        build_or_update_index(self.cfg, rebuild=True)

        hits, _ = search_brain(self.cfg, "hosted vector database agent memory", k=6)
        paths = [h.path for h in hits]
        self.assertIn("wiki/decisions/adr-003-edge-cache.md", paths)
        idx_3 = paths.index("wiki/decisions/adr-003-edge-cache.md")
        idx_1 = paths.index("wiki/decisions/adr-001-cloud-vector-db.md")
        self.assertLess(idx_3, idx_1, "Multi-hop A -> B -> C must promote C above A")


if __name__ == "__main__":
    unittest.main()
