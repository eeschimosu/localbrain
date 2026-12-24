# LocalBrain

**One private, local-first, git-synced shared brain for Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf, and T3 Code.**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](packages/engine/pyproject.toml)
[![MCP JSON-RPC 2.0](https://img.shields.io/badge/MCP-JSON--RPC%202.0-orange.svg)](docs/ARCHITECTURE.md)
[![Live Demo](https://img.shields.io/badge/Demo-localbrain.iglustar.io-black.svg)](https://localbrain.iglustar.io)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="apps/web/public/hero-dark.webp">
  <img src="apps/web/public/hero-light.webp" width="1280" height="543" alt="A machined metal box packed with index cards. One card with an orange edge stands above a worn grey card, and woven cables run from the back of the box.">
</picture>

Plain Markdown in your own git repository is the sole source of truth—no hosted vector database, no cloud lock-in, and zero third-party data uploads. On every machine, LocalBrain builds a disposable SQLite WAL index outside git (`~/.cache/localbrain/`) combining **SQLite FTS5 BM25** with **local embeddings** (optional quantized ONNX `bge-small-en-v1.5` over a Unix socket daemon, or a zero-dependency `hashed-256` vector fallback fused via Reciprocal Rank Fusion), serves a **JSON-RPC 2.0 MCP server** (stdio and Streamable HTTP) with supersession-aware recall and `--as-of` time-travel, merges concurrent multi-machine edits via a line-level 3-way git driver (`merge=lines`), and runs **gitleaks + built-in secret rules** before every proposal or push.

- **Interactive Live Demo & Docs:** [localbrain.iglustar.io](https://localbrain.iglustar.io)
- **15-Second Demo Video:** [demo.mp4](apps/web/public/samples/demo.mp4)
- **Live Read-Only Demo MCP Endpoint:** `POST https://localbrain.iglustar.io/mcp` (discovery: [`/.well-known/mcp.json`](https://localbrain.iglustar.io/.well-known/mcp.json), [`/openapi.json`](https://localbrain.iglustar.io/openapi.json), [`/llms.txt`](https://localbrain.iglustar.io/llms.txt))

---

## 60-Second Quickstart

Zero external Python dependencies required (Python 3.12+ standard library only).

### 1. Install & initialize a vault

```bash
# Option A: uv tool (installs `localbrain` and `localbrain-mcp` onto PATH)
uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain

# Option B: pip / editable install from clone
git clone https://github.com/eeschimosu/localbrain
cd localbrain
pip install ./packages/engine
# Optional local ONNX embeddings (bge-small-en-v1.5):
# pip install "./packages/engine[embeddings]"
localbrain init ~/brain

# Option C: Nix profile
nix profile install github:eeschimosu/localbrain && localbrain init ~/brain
```

### 2. Search, time-travel, and verify health

```bash
# Hybrid FTS5 + dense vector recall (promotes ADR-002 above superseded ADR-001)
localbrain --root ~/brain search "hosted vector database"

# Time-travel to what was true before a decision was superseded
localbrain --root ~/brain search "hosted vector database" --as-of 2026-09-01

# Inspect links, vault health, and recall latency budget
localbrain --root ~/brain health
localbrain --root ~/brain eval
```

### 3. Sync across machines (secret-scanned, zero merge markers)

```bash
# Create an optional LAN/Tailscale bare failover remote
localbrain --root ~/brain sync init-bare /path/to/brain.git

# Secret-scan (built-in rules + gitleaks), commit, merge=lines reconcile, and push
localbrain --root ~/brain sync push -m "update architecture notes"
```

---

## Connect to Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf & T3 Code

Generate and apply ready-to-use MCP configs (stdio or `--transport http`, with `--scope thin` / `--readonly` and automatic `.bak` backups) for all 7 supported harnesses in one command:

```bash
localbrain --root ~/brain connect --harness all --apply
```

### Claude Code (`~/.claude.json`) & Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "localbrain": {
      "type": "stdio",
      "command": "localbrain-mcp",
      "args": [],
      "env": {
        "LOCALBRAIN_ROOT": "/path/to/your/brain"
      }
    }
  }
}
```

> If you installed only the `localbrain` wrapper, set `"command": "localbrain"` and `"args": ["mcp"]`.

### OpenAI Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.localbrain]
command = "localbrain-mcp"
args = []
env = { LOCALBRAIN_ROOT = "/path/to/your/brain" }
```

### Streamable HTTP MCP (localhost or remote thin scope)

```bash
# Binds to 127.0.0.1:9447 by default; thin scope hides private/, raw/, ledger/
localbrain --root ~/brain mcp --http --scope thin --readonly
```

Set `LOCALBRAIN_MCP_TOKEN` to require constant-time Bearer token auth on HTTP requests.

---

## Measured Local Benchmarks

Measured locally with `pnpm bench` ([`benchmarks/run_bench.py`](benchmarks/run_bench.py)) using SQLite WAL mode, FTS5 BM25 (`porter unicode61`), and `hashed-256` vectors with RRF (`k=40`), 24 warm queries per corpus scale, strict `< 50 ms` p95 gate:

| Corpus Size | Hybrid p50 | Hybrid p95 | BM25-only p50 | Full Index Build | `< 50 ms` Gate |
|---|---:|---:|---:|---:|---|
| 100 notes | **4.30 ms** | 6.30 ms | 2.76 ms | 68.9 ms | PASS |
| 500 notes | **12.55 ms** | 18.46 ms | 5.16 ms | 317 ms | PASS |
| 1,000 notes | **23.03 ms** | 33.09 ms | 7.93 ms | 734 ms | PASS |

The [benchmark section of the site](https://localbrain.iglustar.io/#benchmarks) also runs the same notes and queries in your browser. It uses a JavaScript port of the ranking code, checked against golden results from the Python engine, so its timings are not engine timings.

Reproduce on your own hardware:

```bash
PYTHONPATH=packages/engine/src python3 benchmarks/run_bench.py
```

---

## Why LocalBrain?

- **Pointer-first retrieval:** `search` returns compact `{ path, line, title, score, arms, superseded_by }` pointers instead of flooding context windows. Agents selectively call `get` with `--lines 1-40`.
- **Supersession & `--as-of` time-travel:** Notes declare `superseded_by: "[[adr-002]]"` and `valid_from: YYYY-MM-DD`. Multi-hop chains (`A -> B -> C`) resolve cleanly with cycle guards, promoting the active decision automatically while preserving historical recall.
- **Conflict-free multi-machine git sync:** A custom `merge=lines` 3-way git driver deletes lines either machine removed (fixing the line-resurrection bug of `merge=union`) while keeping additions from both hosts. Unresolvable prose conflicts write a `.conflict-<host>-<timestamp>` sidecar instead of corrupting Markdown with `<<<<<<<` markers.
- **Defense-in-depth security:** Symlink-confined reads (`confine_path`), prompt-injection data-boundary notices, `inbox/` quarantine (unindexed until human promotion), `--scope thin` directory isolation, atomic multi-agent task leases, and built-in secret rules + `gitleaks` (which also rejects `gitleaks:allow` bypass markers).
- **Local Web Memory Explorer:** Optional Hono 4 + React 19 UI (`apps/explorer`) bound to `127.0.0.1:4317` for live search, wikilink graph inspection, and vault health checks. Launch locally with `LOCALBRAIN_ROOT=~/brain pnpm --filter @localbrain/explorer dev:api`.

---

## Repository Layout

| Path | Description |
|---|---|
| [`packages/engine`](packages/engine) | Zero-dependency Python 3.12+ CLI (`localbrain`), SQLite FTS5 + ONNX/hashed-256 hybrid index, `merge=lines` git sync, secret guard, atomic task leases, and JSON-RPC 2.0 MCP server (`localbrain-mcp`). |
| [`packages/cli`](packages/cli) | Thin Node launcher (`npx localbrain`) delegating to the local Python engine. |
| [`apps/explorer`](apps/explorer) | Local Web Memory Explorer (Hono 4 API + Vite 8 + React 19 + TypeScript 7). |
| [`apps/web`](apps/web) | Interactive docs, live vault playground, and read-only Streamable HTTP MCP Worker (Astro 5 + Cloudflare Workers). |
| [`companion/swift`](companion/swift) | Swift 6 `LocalBrainKit` package for the macOS Menu-Bar & iOS Companion. |
| [`benchmarks`](benchmarks) | Reproducible 100 / 500 / 1,000-note sub-50 ms retrieval benchmark suite. |
| [`docs`](docs) | [Architecture](docs/ARCHITECTURE.md), [Threat Model](docs/SECURITY.md), [Swift Companion Spec](docs/COMPANION-SWIFT-SPEC.md), [Cloudflare Routing](docs/DOMAIN-AND-CLOUDFLARE.md), and [Human-Role Reviews](docs/HUMAN-ROLE-REVIEWS.md). |

---

## Development

```bash
pnpm install
pnpm test         # Python engine tests + hygiene guard + Vitest API/Worker tests
pnpm bench        # 100 / 500 / 1,000-note sub-50 ms benchmark gate
pnpm lint         # oxlint
pnpm format:check # oxfmt
pnpm typecheck    # TypeScript 7
pnpm build        # Vite 8 Explorer + Astro 5 Landing Page + Worker bundle
pnpm test:e2e     # Playwright E2E across desktop (1440x900) and mobile (390x844)
```

---

## Security & Contributing

- **Security Policy & Reporting:** See [SECURITY.md](SECURITY.md) and our full threat model in [docs/SECURITY.md](docs/SECURITY.md).
- **Contributing:** PRs and issues are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md).
- **License:** MIT Open Core. See [LICENSE](LICENSE).
