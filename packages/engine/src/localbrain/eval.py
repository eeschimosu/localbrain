"""Recall & latency evaluation suite with sub-50 ms retrieval verification."""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from .config import BrainConfig
from .embeddings import get_embedder
from .index import build_or_update_index, search_brain


def run_eval(
    cfg: BrainConfig,
    *,
    eval_file: Path | None = None,
    k: int = 3,
    use_vectors: bool = True,
    p95_budget_ms: float = 50.0,
) -> dict:
    target = eval_file or cfg.eval_file
    if not target or not target.is_file():
        raise FileNotFoundError(f"Eval file not found: {target or '(not configured in brain.toml)'}")

    cases = json.loads(target.read_text(encoding="utf-8"))
    embedder = get_embedder(cfg.embed_backend, cfg.onnx_model_dir, cfg.socket_path) if use_vectors else None
    build_or_update_index(cfg, rebuild=False, embed=use_vectors, embedder=embedder)

    hit_at_1 = 0
    hit_at_k = 0
    latencies: list[float] = []
    details: list[dict] = []

    for case in cases:
        query = str(case["query"])
        expected = [str(p) for p in case.get("expected", [])]
        as_of = case.get("as_of")
        hits, elapsed_ms = search_brain(
            cfg,
            query,
            k=k,
            as_of=as_of,
            use_vectors=use_vectors,
            embedder=embedder,
            auto_update=False,
        )
        latencies.append(elapsed_ms)
        top_paths = [h.path for h in hits]
        matched_1 = bool(top_paths and top_paths[0] in expected)
        matched_k = any(p in expected for p in top_paths)
        if matched_1:
            hit_at_1 += 1
        if matched_k:
            hit_at_k += 1
        details.append(
            {
                "id": case.get("id", query[:24]),
                "query": query,
                "expected": expected,
                "top_paths": top_paths,
                "hit_at_1": matched_1,
                "hit_at_k": matched_k,
                "latency_ms": elapsed_ms,
            }
        )

    total = len(cases)
    sorted_lat = sorted(latencies)
    p50 = round(statistics.median(sorted_lat), 2) if sorted_lat else 0.0
    p95_idx = min(len(sorted_lat) - 1, max(0, int(len(sorted_lat) * 0.95) - 1)) if sorted_lat else 0
    p95 = round(sorted_lat[p95_idx], 2) if sorted_lat else 0.0

    return {
        "total": total,
        "hit_at_1": hit_at_1,
        "hit_at_k": hit_at_k,
        "k": k,
        "hit_at_1_rate": round((hit_at_1 / total) if total else 0.0, 4),
        "hit_at_k_rate": round((hit_at_k / total) if total else 0.0, 4),
        "p50_ms": p50,
        "p95_ms": p95,
        "p95_budget_ms": p95_budget_ms,
        "within_budget": p95 <= p95_budget_ms,
        "use_vectors": use_vectors,
        "embed_backend": embedder.name if embedder else "bm25-only",
        "details": details,
    }
