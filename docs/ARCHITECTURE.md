# LocalBrain Architecture

## Core Design Principles

1. **Plain Markdown in git is the sole source of truth.** Every note, ADR, preference, and task is an ordinary `.md` file with YAML frontmatter. No proprietary database lock-in, no SaaS dependency, full `git log` and `git blame` provenance.
2. **Disposable per-machine index outside git.** Each machine maintains its own SQLite WAL database under `~/.cache/localbrain/<vault-hash>/index.db` containing FTS5 full-text tables, wikilink adjacency lists, and chunk vectors. Database files are never committed.
3. **One store, three doors.** Direct filesystem access, the `localbrain` CLI, and the `localbrain-mcp` server all execute the exact same search, supersession, confinement, and secret-guard code paths.
4. **Pointer-first retrieval.** Search returns compact pointers (`path`, `line`, `title`, `score`, `arms`, `superseded_by`) instead of dumping kilobytes of raw prose into an agent context window. Agents selectively call `get` with line ranges.

## Hybrid Retrieval Pipeline

```mermaid
flowchart LR
  Q["Query + optional --as-of"] --> BM25["SQLite FTS5 BM25 (porter unicode61)"]
  Q --> VEC["Local Embedder (ONNX bge-small / hashed-128)"]
  BM25 --> RRF["Reciprocal Rank Fusion (k=40)"]
  VEC --> RRF
  RRF --> SUP["Supersession Resolver (superseded_by + valid_from)"]
  SUP --> HIT["Ranked Pointers + Line Locator"]
```

### Column Weighting & RRF Formula
- **FTS5 weights:** `name=8.0`, `title=6.0`, `description=5.0`, `tags=4.0`, `body=1.0`.
- **Reciprocal Rank Fusion:** `score = 1.35 / (40 + rank_bm25) + 1.00 / (40 + rank_vec) + title_exact_boost`.
- **Supersession semantics:** If a retrieved page sets `superseded_by: "[[successor]]"` and the successor's `valid_from <= as_of`, the successor is promoted directly above the superseded page (`arms` includes `"successor"`) and the superseded page is marked with `superseded_by`. Passing `--as-of YYYY-MM-DD` earlier than `valid_from` cleanly time-travels to the historical decision.

### Pluggable Embedding Layer
- **Zero-config default (`hashed-128`):** Deterministic 128-dim L2-normalized feature-hash vectors over word unigrams, bigrams, prefixes, and character 3-grams. Requires zero third-party packages and delivers sub-10 ms hybrid retrieval at 100 notes and 25 ms p50 at 1,000 notes.
- **Optional ONNX (`onnx-bge-small`):** Install `localbrain[embeddings]` (`onnxruntime`, `tokenizers`, `numpy`) and point `onnx_model_dir` at a local quantized `bge-small-en-v1.5` directory. Run `localbrain embed-serve` to hold the session warm over a `0600` Unix domain socket (`~/.cache/localbrain/<hash>/embed.sock`).

## Conflict-Free Multi-Machine Git Sync

- **Line-level 3-way merge (`merge=lines`):** Configured via `.gitattributes` and `git config merge.lines.driver`. Drops lines present in base that either side deleted (avoiding the line-resurrection bug of `merge=union`) while preserving new lines from both hosts.
- **Zero merge markers:** Unresolvable prose conflicts never write `<<<<<<<` markers into canonical notes; the remote version remains canonical and the local copy is preserved next to it as `<file>.conflict-<host>-<UTC-stamp>`.
- **Multi-remote failover:** Configure multiple remotes in `brain.toml` (e.g., GitHub + private LAN/Tailscale bare repo created via `localbrain sync init-bare`). Push writes to every reachable remote and reconciles cleanly when connectivity returns.

## Measured Benchmarks (`benchmarks/run_bench.py`)

| Corpus Size | Index Build | Hybrid p50 (`hashed-256`) | Hybrid p95 (`hashed-256`) | BM25-only p50 | Budget (< 50 ms p95) |
|---|---:|---:|---:|---:|---|
| 100 notes | 104 ms | 7.60 ms | 9.84 ms | 5.33 ms | PASS |
| 500 notes | 557 ms | 21.50 ms | 25.27 ms | 9.00 ms | PASS |
| 1,000 notes | 1,203 ms | 33.86 ms | 41.37 ms | 10.68 ms | PASS |
