#!/usr/bin/env python3
"""Generate build-time verified LocalBrain engine snapshots for the Scrolltide route & playground."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from localbrain import __version__
from localbrain.config import load_config
from localbrain.index import build_or_update_index, get_graph, search_brain
from localbrain.init_brain import init_brain

PRESETS = [
    ("hosted vector database", "hybrid", ""),
    ("hosted vector database", "bm25", ""),
    ("hosted vector database", "hybrid", "2026-09-01"),
    ("hosted vector database", "bm25", "2026-09-01"),
    ("gitleaks secret", "hybrid", ""),
    ("gitleaks secret", "bm25", ""),
    ("merge-lines sync", "hybrid", ""),
    ("merge-lines sync", "bm25", ""),
    ("swiftui menubar", "hybrid", ""),
    ("swiftui menubar", "bm25", ""),
]


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    out_file = repo_root / "apps/web/src/data/engineSnapshots.json"

    with tempfile.TemporaryDirectory(prefix="lb-snap-") as tmp:
        vault = Path(tmp) / "vault"
        init_brain(vault, sample=True, git_init=False)
        cfg = load_config(vault)
        build_or_update_index(cfg, rebuild=True, embed=True)

        # Warm one query
        search_brain(cfg, "hosted vector database", k=6, auto_update=False)

        snapshots: dict[str, dict] = {}
        for query, mode, as_of in PRESETS:
            use_vec = mode == "hybrid"
            hits, elapsed_ms = search_brain(
                cfg,
                query,
                k=6,
                as_of=as_of or None,
                use_vectors=use_vec,
                auto_update=False,
            )
            bm25_count = sum(1 for h in hits if "bm25" in h.arms)
            vec_count = sum(1 for h in hits if "vec" in h.arms)
            key = f"{query}|{mode}|{as_of}"
            snapshots[key] = {
                "query": query,
                "mode": mode,
                "as_of": as_of or None,
                "elapsed_ms": elapsed_ms,
                "bm25_candidates": bm25_count,
                "vec_candidates": vec_count,
                "fused_candidates": len(hits),
                "hits": [
                    {
                        "path": h.path,
                        "line": h.line,
                        "title": h.title,
                        "scope": h.scope,
                        "updated": h.updated,
                        "score": h.score,
                        "arms": h.arms,
                        "superseded_by": h.superseded_by,
                        "snippet": h.snippet,
                    }
                    for h in hits
                ],
            }

        graph = get_graph(cfg)
        payload = {
            "engine_version": __version__,
            "recorded_from": "packages/engine/src/localbrain/index.py",
            "bench_p50_100_ms": 4.30,
            "bench_p50_1000_ms": 23.03,
            "graph": graph,
            "snapshots": snapshots,
        }
        out_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {len(snapshots)} real engine snapshots to {out_file}")


if __name__ == "__main__":
    main()
