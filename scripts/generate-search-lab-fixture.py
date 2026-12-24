#!/usr/bin/env python3
"""Record golden values from the real engine for the landing page's in-browser search port.

apps/web/src/data/searchLab.ts re-implements hashed-256 vectors, FTS5 ranking and rank fusion in
TypeScript. searchLab.test.ts checks it against this file, so the page cannot drift from the engine.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "packages/engine/src"))
sys.path.insert(0, str(REPO_ROOT / "benchmarks"))

from localbrain.config import load_config  # noqa: E402
from localbrain.embeddings import HashedDenseEmbedder, dot_similarity  # noqa: E402
from localbrain.index import build_or_update_index, search_brain  # noqa: E402
from localbrain.init_brain import init_brain  # noqa: E402
from localbrain.parser import chunk_document, parse_markdown  # noqa: E402
from run_bench import QUERIES, note_markdown  # noqa: E402

OUT_FILE = REPO_ROOT / "packages/engine/tests/fixtures/search_lab.json"
LAB_QUERIES = [
    "hosted vector database",
    "embeding vectr",
    "conflicting merges",
    "leaked credentials scanning",
    "gitleaks secret",
    "merge-lines sync",
    "swiftui menubar",
    "how do I connect codex",
    "zebra xylophone",
]


def record(root: Path, queries: list[str], embedder: HashedDenseEmbedder, *, cosines: bool) -> list[dict]:
    cfg = load_config(root)
    build_or_update_index(cfg, rebuild=True, embed=True, embedder=embedder)
    paths = sorted(p.relative_to(root).as_posix() for p in root.rglob("*.md"))
    out = []
    for query in queries:
        case: dict = {"query": query}
        for mode, use_vectors in (("hybrid", True), ("bm25", False)):
            hits, _ = search_brain(cfg, query, k=6, use_vectors=use_vectors, embedder=embedder, auto_update=False)
            case[mode] = [{"path": h.path, "score": h.score, "arms": h.arms} for h in hits]
        if cosines:
            q_vec = embedder.embed([query])[0]
            hit_paths = {h["path"] for h in case["hybrid"]}
            case["cosine"] = {}
            for rel in paths:
                if rel in hit_paths:
                    chunks = chunk_document(parse_markdown(rel, (root / rel).read_text(encoding="utf-8")))
                    case["cosine"][rel] = round(max(dot_similarity(q_vec, v) for v in embedder.embed(chunks)), 5)
        out.append(case)
    return out


def main() -> None:
    embedder = HashedDenseEmbedder()
    with tempfile.TemporaryDirectory(prefix="lb-lab-") as tmp:
        vault = Path(tmp) / "vault"
        init_brain(vault, sample=True, git_init=False)
        sample = record(vault, LAB_QUERIES, embedder, cosines=True)

        bench = Path(tmp) / "bench"
        (bench / "wiki").mkdir(parents=True)
        (bench / "brain.toml").write_text('[brain]\nname = "Bench"\n', encoding="utf-8")
        for i in range(100):
            (bench / "wiki" / f"note-{i:04d}.md").write_text(note_markdown(i, 100), encoding="utf-8")
        bench_cases = record(bench, QUERIES, embedder, cosines=False)

    payload = {
        "recorded_from": "packages/engine/src/localbrain/index.py",
        "bench_note_7_of_100": note_markdown(7, 100),
        "sample": sample,
        "bench_100": bench_cases,
    }
    OUT_FILE.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(sample) + len(bench_cases)} golden queries to {OUT_FILE.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
