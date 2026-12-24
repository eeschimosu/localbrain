#!/usr/bin/env python3
"""Sub-50 ms retrieval benchmark suite across 100, 500, and 1,000 Markdown documents."""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

from localbrain.config import load_config
from localbrain.embeddings import HashedDenseEmbedder
from localbrain.index import build_or_update_index, search_brain

TOPICS = [
    ("sqlite", "fts5", "wal", "hybrid", "indexing", "bm25", "checkpoint"),
    ("kubernetes", "ingress", "envoy", "mtls", "grpc", "loadbalancer", "service-mesh"),
    ("postgres", "vacuum", "btree", "partitioning", "replication", "pgbouncer", "wal"),
    ("cloudflare", "workers", "r2", "d1", "wrangler", "kv", "zero-trust"),
    ("swift", "swiftui", "menubar", "actors", "concurrency", "spotlight", "shortcuts"),
    ("security", "gitleaks", "symlinks", "sandbox", "oauth", "passkeys", "audit"),
    ("git", "rebase", "merge-driver", "submodules", "worktrees", "bisect", "hooks"),
    ("onnx", "quantization", "embeddings", "cosine", "tokenizer", "inference", "bge"),
]

QUERIES = [
    "sqlite fts5 wal checkpoint tuning",
    "cloudflare workers d1 wrangler deployment",
    "gitleaks pre-push secret scanning symlinks",
    "swiftui menubar actors concurrency",
    "git merge-driver worktrees conflict free",
    "onnx quantized bge embeddings cosine",
    "postgres vacuum btree replication",
    "envoy mtls grpc ingress loadbalancer",
]


def note_markdown(i: int, num_docs: int) -> str:
    """Synthetic note `i` of a `num_docs` corpus. Mirrored by benchNote() in apps/web/src/data/searchLab.ts."""
    topic = TOPICS[i % len(TOPICS)]
    title = f"Engineering Note {i:04d} on {topic[0].title()} {topic[1].upper()}"
    return (
        f"---\ntitle: {title}\ntype: wiki\nstatus: active\nupdated: 2026-12-{(i % 28) + 1:02d}\n"
        f"valid_from: 2026-12-01\ntags: [{', '.join(topic[:4])}]\n"
        f"description: Operational guidance for {topic[0]} {topic[1]} and {topic[2]} in service #{i}.\n---\n\n"
        f"# {title}\n\n"
        f"Detailed architecture notes covering {', '.join(topic)}. "
        f"When tuning {topic[0]} at scale, measure {topic[3]} and {topic[4]} latency before changing defaults. "
        f"Cross-reference [[note-{(i + 1) % num_docs:04d}]] for rollout history.\n"
    )


def bench_scale(num_docs: int) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"lb-bench-{num_docs}-") as tmp:
        root = Path(tmp) / "vault"
        (root / "wiki").mkdir(parents=True)
        (root / "brain.toml").write_text('[brain]\nname = "Bench"\n', encoding="utf-8")

        for i in range(num_docs):
            (root / "wiki" / f"note-{i:04d}.md").write_text(note_markdown(i, num_docs), encoding="utf-8")

        cfg = load_config(root)
        embedder = HashedDenseEmbedder()
        idx_res = build_or_update_index(cfg, rebuild=True, embed=True, embedder=embedder)

        # Warm one query, then measure 24 queries (3 passes over QUERIES)
        search_brain(cfg, QUERIES[0], k=8, embedder=embedder, auto_update=False)

        hybrid_lat: list[float] = []
        bm25_lat: list[float] = []
        for _ in range(3):
            for q in QUERIES:
                t0 = time.perf_counter()
                hits, _ = search_brain(cfg, q, k=8, use_vectors=True, embedder=embedder, auto_update=False)
                hybrid_lat.append((time.perf_counter() - t0) * 1000.0)
                assert len(hits) > 0, f"Empty hits for {q}"

                t1 = time.perf_counter()
                search_brain(cfg, q, k=8, use_vectors=False, auto_update=False)
                bm25_lat.append((time.perf_counter() - t1) * 1000.0)

        def stats(vals: list[float]) -> dict:
            s = sorted(vals)
            p95 = s[min(len(s) - 1, int(len(s) * 0.95))]
            return {
                "p50_ms": round(statistics.median(s), 2),
                "p95_ms": round(p95, 2),
                "max_ms": round(max(s), 2),
            }

        h_stats = stats(hybrid_lat)
        b_stats = stats(bm25_lat)
        return {
            "docs": num_docs,
            "index_build_ms": idx_res["elapsed_ms"],
            "hybrid": h_stats,
            "bm25_only": b_stats,
            "sub_50ms_pass": h_stats["p95_ms"] < 50.0,
        }


def main() -> int:
    results = [bench_scale(n) for n in (100, 500, 1000)]
    all_pass = all(r["sub_50ms_pass"] for r in results)
    report = {"budget_ms": 50.0, "all_pass": all_pass, "scales": results}
    print(json.dumps(report, indent=2))
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
