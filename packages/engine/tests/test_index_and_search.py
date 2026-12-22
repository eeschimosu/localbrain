"""Tests for SQLite FTS5 + vector hybrid indexing, incremental updates, and sub-50 ms search."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from localbrain.config import load_config
from localbrain.eval import run_eval
from localbrain.index import build_or_update_index, index_stats, lint_brain, search_brain
from localbrain.init_brain import init_brain


class TestIndexAndSearch(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lb-test-")
        self.root = Path(self.tmp.name) / "vault"
        self.init_res = init_brain(self.root, sample=True, git_init=True)
        self.cfg = load_config(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_init_and_stats(self) -> None:
        stats = index_stats(self.cfg)
        self.assertGreaterEqual(stats["total_docs"], 10)
        self.assertEqual(stats["vector_coverage"], 1.0)
        self.assertGreater(stats["links_resolved"], 0)
        # inbox/ must never be indexed
        self.assertNotIn("inbox", stats["scopes"])

    def test_hybrid_search_finds_architecture_and_is_fast(self) -> None:
        hits, elapsed_ms = search_brain(self.cfg, "sqlite fts5 onnx hybrid retrieval")
        self.assertGreater(len(hits), 0)
        self.assertIn(
            hits[0].path,
            ("wiki/architecture/storage-engine.md", "wiki/decisions/adr-002-local-sqlite-hybrid.md"),
        )
        self.assertIn("bm25", hits[0].arms)
        self.assertIn("vec", hits[0].arms)
        self.assertLess(elapsed_ms, 50.0)

    def test_incremental_update_tracks_add_edit_delete(self) -> None:
        res1 = build_or_update_index(self.cfg, rebuild=False)
        self.assertEqual(res1["added"], 0)
        self.assertEqual(res1["updated"], 0)

        new_note = self.root / "wiki/guides/custom-note.md"
        new_note.write_text(
            "---\ntitle: Quantum Pickle Guide\nstatus: active\nupdated: 2026-12-20\n---\n\n# Quantum Pickle Guide\n\nFermented telemetry pipelines.\n",
            encoding="utf-8",
        )
        res2 = build_or_update_index(self.cfg, rebuild=False)
        self.assertEqual(res2["added"], 1)

        hits, _ = search_brain(self.cfg, "quantum pickle fermented")
        self.assertEqual(hits[0].path, "wiki/guides/custom-note.md")

        new_note.unlink()
        res3 = build_or_update_index(self.cfg, rebuild=False)
        self.assertEqual(res3["deleted"], 1)

    def test_eval_suite_hits_high_recall_under_50ms(self) -> None:
        report = run_eval(self.cfg, k=3, p95_budget_ms=50.0)
        self.assertEqual(report["total"], 8)
        self.assertGreaterEqual(report["hit_at_k_rate"], 0.875)
        self.assertTrue(report["within_budget"], f"p95 {report['p95_ms']} ms exceeded 50 ms")

    def test_lint_reports_clean_sample_brain(self) -> None:
        lint = lint_brain(self.cfg)
        self.assertEqual(lint["dangling_supersession"], [])
        self.assertEqual(lint["unresolved_links"], [])

    def test_nonsense_query_returns_zero_false_positive_hits(self) -> None:
        hits, _ = search_brain(self.cfg, "zzzznonexistentzzzz")
        self.assertEqual(hits, [])

    def test_incremental_update_detects_same_size_same_mtime_edit(self) -> None:
        import os

        target = self.root / "wiki/guides/same-size.md"
        target.write_text("---\ntitle: Alpha\nstatus: active\nupdated: 2026-12-20\n---\n\nAAAA uniquealpha\n", encoding="utf-8")
        build_or_update_index(self.cfg, rebuild=False)
        st = target.stat()

        # Replace with identical byte length and restore exact original mtime_ns
        target.write_text("---\ntitle: Bravo\nstatus: active\nupdated: 2026-12-20\n---\n\nBBBB uniquebravo\n", encoding="utf-8")
        os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))

        res = build_or_update_index(self.cfg, rebuild=False)
        self.assertEqual(res["updated"], 1)
        hits, _ = search_brain(self.cfg, "uniquebravo")
        self.assertEqual(hits[0].path, "wiki/guides/same-size.md")


if __name__ == "__main__":
    unittest.main()
