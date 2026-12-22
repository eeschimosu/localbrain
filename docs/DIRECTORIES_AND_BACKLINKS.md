# LocalBrain — Gate 3 MCP & Developer Directory Dossier

> **Status:** Drafts only. Do **not** submit externally or open upstream PRs until launch approval is given.
> **Canonical URL:** `https://localbrain.iglustar.io`
> **Repository:** `https://github.com/eeschimosu/localbrain` (MIT)
> **Privacy Policy:** `https://localbrain.iglustar.io/privacy`
> **Live Read-Only Demo MCP:** `POST https://localbrain.iglustar.io/mcp` (discovery: `/.well-known/mcp.json`, `/openapi.json`, `/llms.txt`)

---

## 1. Shared Canonical Metadata

Use these consistent facts across every listing:

- **Name:** LocalBrain
- **One-liner (78 chars):** Local-first, git-synced AI memory (SQLite FTS5 + ONNX + MCP) for coding agents
- **Tagline (57 chars):** One git-synced Markdown brain for every AI coding agent.
- **License:** MIT Open Source
- **Runtime:** Python 3.12+ (zero required dependencies; optional `onnxruntime` for `bge-small-en-v1.5`)
- **MCP Transports:** `stdio` (`localbrain-mcp`), Streamable HTTP (`localbrain mcp --http`), live public read-only demo (`POST https://localbrain.iglustar.io/mcp`)
- **MCP Tools (Local Full Scope):** `search`, `get`, `links`, `recent`, `where`, `task_list`, `task_lease`, `propose`, `health`
- **MCP Tools (Public Demo Read-Only):** `search`, `get`, `graph`
- **Measured Benchmarks (`benchmarks/run_bench.py`, SQLite WAL + FTS5 + `hashed-256` RRF):**
  - 100 notes: `4.29 ms` p50 / `4.69 ms` p95
  - 500 notes: `15.84 ms` p50 / `18.59 ms` p95
  - 1,000 notes: `29.88 ms` p50 / `38.99 ms` p95

---

## 2. MCP Directories

### 2.1 `mcp.so`

**Submission JSON / Form Payload:**

```json
{
  "name": "LocalBrain",
  "slug": "localbrain",
  "repository": "https://github.com/eeschimosu/localbrain",
  "homepage": "https://localbrain.iglustar.io",
  "privacy_url": "https://localbrain.iglustar.io/privacy",
  "license": "MIT",
  "category": "Knowledge & Memory",
  "tags": ["memory", "knowledge-graph", "sqlite", "fts5", "onnx", "git", "local-first", "gitleaks"],
  "transports": ["stdio", "streamable-http"],
  "remote_demo_endpoint": "https://localbrain.iglustar.io/mcp",
  "mcp_manifest": "https://localbrain.iglustar.io/.well-known/mcp.json",
  "short_description": "Local-first, git-synced Markdown memory appliance with SQLite FTS5 + ONNX hybrid search, supersession time-travel, gitleaks guard, and MCP server.",
  "install_command": "uvx --from git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine localbrain init ~/brain",
  "mcp_config": {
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
}
```

**Copy:**
> LocalBrain gives Claude Code, Cursor, Codex, Gemini, and T3 Code one private, git-synced Markdown brain with sub-50 ms SQLite FTS5 + local ONNX hybrid search. Notes stay plain `.md` files in your own git repo; each machine builds a disposable index outside git (`~/.cache/localbrain/`). Includes supersession chains (`superseded_by` + `--as-of` time-travel), a `merge=lines` 3-way git sync driver, symlink confinement, `inbox/` quarantine, thin-scope filtering, and built-in secret rules + `gitleaks` before every write or push.

---

### 2.2 `Glama.ai`

**Suggested `glama.json` (optional repo-root descriptor when claiming on Glama):**

```json
{
  "$schema": "https://glama.ai/mcp/schemas/server.json",
  "maintainers": ["eeschimosu"],
  "name": "LocalBrain",
  "description": "Local-first, git-synced AI memory MCP server backed by plain Markdown, SQLite FTS5, and local ONNX embeddings.",
  "homepage": "https://localbrain.iglustar.io",
  "privacyPolicyUrl": "https://localbrain.iglustar.io/privacy",
  "repository": "https://github.com/eeschimosu/localbrain",
  "license": "MIT",
  "transports": ["stdio", "streamable-http"],
  "tools": [
    "search",
    "get",
    "links",
    "recent",
    "where",
    "task_list",
    "task_lease",
    "propose",
    "health"
  ]
}
```

**Submission Copy:**
> Plain Markdown in git as the single source of truth for AI coding agents. LocalBrain runs locally over stdio (`localbrain-mcp`) or Streamable HTTP (`localbrain mcp --http`), returning compact pointer hits (`path`, `line`, `score`, `superseded_by`) in under 30 ms p50 across 1,000 notes. Zero cloud lock-in, zero telemetry, symlink-confined reads, `inbox/` quarantine for agent proposals, and mandatory `gitleaks` scanning before git sync. Try the live read-only Streamable HTTP demo at `https://localbrain.iglustar.io/mcp`.

---

### 2.3 `Smithery.ai`

**Directory Metadata JSON / Config Reference:**

```json
{
  "qualifiedName": "eeschimosu/localbrain",
  "displayName": "LocalBrain",
  "description": "Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP) for Claude Code, Cursor, Codex, and Gemini.",
  "homepage": "https://localbrain.iglustar.io",
  "privacyUrl": "https://localbrain.iglustar.io/privacy",
  "repository": "https://github.com/eeschimosu/localbrain",
  "license": "MIT",
  "remoteUrl": "https://localbrain.iglustar.io/mcp",
  "wellKnown": "https://localbrain.iglustar.io/.well-known/mcp.json",
  "runtime": "python",
  "startCommand": {
    "type": "stdio",
    "command": "uvx",
    "args": [
      "--from",
      "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine",
      "localbrain-mcp"
    ],
    "env": {
      "LOCALBRAIN_ROOT": "/path/to/your/brain"
    }
  }
}
```

**Submission Copy:**
> Connect Claude Code, Cursor, Codex, and Gemini to one private Markdown vault synced with git. LocalBrain combines SQLite FTS5 BM25 with local embeddings (optional quantized ONNX `bge-small-en-v1.5` or zero-dependency `hashed-256`), resolves ADR supersession chains with `--as-of` time-travel, coordinates multi-agent work with atomic task leases, and enforces symlink confinement + `gitleaks` secret scanning on every proposal and push.

---

### 2.4 `PulseMCP`

**Submission Metadata:**

```json
{
  "name": "LocalBrain",
  "url": "https://github.com/eeschimosu/localbrain",
  "website": "https://localbrain.iglustar.io",
  "privacy_policy": "https://localbrain.iglustar.io/privacy",
  "mcp_endpoint_demo": "https://localbrain.iglustar.io/mcp",
  "category": "Knowledge Base & Memory",
  "license": "MIT",
  "summary": "Zero-dependency Python MCP server turning any git-synced Markdown folder into a sub-50 ms hybrid FTS5 + ONNX shared memory for AI coding agents, complete with supersession ranking, merge=lines sync, and gitleaks protection."
}
```

---

### 2.5 `awesome-mcp-servers` PR Draft (`punkpeye/awesome-mcp-servers` & `modelcontextprotocol/servers`)

**PR Title:**
`Add LocalBrain — local-first, git-synced AI memory MCP server (SQLite FTS5 + ONNX)`

**Markdown Entry (under `Knowledge & Memory`):**
```markdown
- [eeschimosu/localbrain](https://github.com/eeschimosu/localbrain) 🐍 🏠 - Local-first, git-synced Markdown memory appliance with SQLite FTS5 + local ONNX hybrid search, ADR supersession (`--as-of` time-travel), conflict-free `merge=lines` sync, and pre-push `gitleaks` guard ([live read-only MCP demo](https://localbrain.iglustar.io)).
```

**PR Body:**
```markdown
## Summary
Adds **LocalBrain** (`eeschimosu/localbrain`, MIT) under **Knowledge & Memory**.

## Highlights
- **Local-first & zero cloud lock-in:** Plain Markdown in git is canon; disposable SQLite WAL (FTS5 + local ONNX / hashed-256 vectors) index lives in `~/.cache/localbrain/`.
- **Pointer-first hybrid recall:** Sub-50 ms p95 across 1,000 notes (`4.29 ms` p50 at 100 notes, `29.88 ms` p50 at 1,000 notes).
- **Supersession & time-travel:** Multi-hop `superseded_by` resolution promotes current ADRs above superseded ones; `--as-of YYYY-MM-DD` restores historical truth.
- **Security boundaries:** Symlink confinement (`confine_path`), `inbox/` quarantine for agent writes, `--scope thin` directory isolation, and built-in secret rules + `gitleaks` anti-bypass guard.
- **Live read-only demo:** `POST https://localbrain.iglustar.io/mcp` (discovery at `https://localbrain.iglustar.io/.well-known/mcp.json`).
```

---

## 3. Launch Platforms

### 3.1 Show HN

**Title (77 chars):**
`Show HN: LocalBrain – Local-first, git-synced AI memory (SQLite FTS5 + MCP)`

**URL:**
`https://localbrain.iglustar.io`

**Founder First Comment:**
```markdown
Hi HN! I built LocalBrain because every time I switched between Claude Code, Codex, Cursor, or another machine, my AI coding agents forgot architectural decisions we had already settled—or worse, recalled an old decision that had been superseded months ago.

I didn't want to ship proprietary engineering notes to a hosted vector SaaS, so LocalBrain keeps plain Markdown in your own git repo as the sole source of truth:

- **Disposable local index outside git:** Each machine builds a SQLite WAL database in `~/.cache/localbrain/` combining FTS5 BM25 (`porter unicode61`) and local embeddings (optional quantized ONNX `bge-small-en-v1.5` over a Unix socket daemon, or a zero-dep `hashed-256` fallback) fused with Reciprocal Rank Fusion (k=40).
- **Pointer-first retrieval + supersession:** `search` returns compact `{ path, line, title, score, superseded_by }` pointers instead of dumping megabytes into the context window. Notes can declare `superseded_by: "[[adr-002]]"` and `valid_from`; search automatically promotes the successor, and `--as-of YYYY-MM-DD` lets you time-travel to what was true earlier.
- **Conflict-free multi-machine git sync:** A custom `merge=lines` 3-way git merge driver keeps deleted lines deleted (avoiding `merge=union`'s line-resurrection bug) while preserving additions from both hosts. Unresolvable prose conflicts write a `.conflict-<host>-<timestamp>` sidecar instead of committing `<<<<<<<` markers.
- **Defense-in-depth security:** Symlink-confined reads, `inbox/` quarantine (agent-proposed notes are never indexed until promoted by a human), `--scope thin` directory isolation, and built-in secret rules + `gitleaks` (explicitly rejecting `gitleaks:allow` markers) before commits or pushes.

Measured locally with `benchmarks/run_bench.py` (24 warm queries per scale, SQLite WAL + FTS5 + `hashed-256`):
- 100 notes: 4.29 ms p50 / 4.69 ms p95
- 500 notes: 15.84 ms p50 / 18.59 ms p95
- 1,000 notes: 29.88 ms p50 / 38.99 ms p95

The core engine is pure Python 3.12+ stdlib (zero required dependencies, MIT licensed) and exposes a JSON-RPC 2.0 MCP server (`stdio` + Streamable HTTP) plus a local Hono + React Explorer.

Interactive playground (and a live read-only Streamable HTTP `/mcp` endpoint you can curl directly): https://localbrain.iglustar.io
GitHub: https://github.com/eeschimosu/localbrain

Happy to answer questions about the SQLite FTS5 weighting, supersession resolution, or the `merge=lines` git driver!
```

---

### 3.2 Product Hunt

- **Name:** LocalBrain
- **Tagline (57 chars):** One git-synced Markdown brain for every AI coding agent.
- **Topics:** Developer Tools, Artificial Intelligence, Open Source, Productivity, Git
- **Website:** `https://localbrain.iglustar.io`
- **GitHub:** `https://github.com/eeschimosu/localbrain`
- **Pricing:** Free / Open Source (MIT)

**Short Description (246 chars):**
> Give Claude Code, Cursor, Codex, and Gemini one private, git-synced Markdown memory with sub-50 ms SQLite FTS5 + ONNX search, ADR supersession time-travel, conflict-free multi-machine git sync, and mandatory gitleaks secret scanning. Zero cloud lock-in.

**Maker First Comment:**
> Hey Product Hunt! Every AI coding agent starts fresh—and switching between Claude Code, Cursor, Codex, or a second laptop means repeating your architecture decisions over and over.
>
> We built **LocalBrain** (MIT open source) so plain Markdown in your own git repo is your shared AI memory:
> 1. **Fast local hybrid recall:** SQLite FTS5 BM25 + local ONNX/hashed vectors run in `4.29 ms` p50 (100 notes) to `29.88 ms` p50 (1,000 notes) with zero cloud round-trips.
> 2. **Supersession & `--as-of` time-travel:** When `ADR-002` supersedes `ADR-001`, agents automatically get the current decision first—while still letting you query historical state.
> 3. **Safe multi-machine sync:** Custom `merge=lines` git driver + built-in secret rules & `gitleaks` guard block accidental API keys before they ever reach a remote.
> 4. **One-command connect:** `localbrain connect --harness all` wires up Claude Code, Codex, Gemini, and T3 Code to the same local MCP server.
>
> Try the live interactive playground (no signup required) at https://localbrain.iglustar.io — would love your feedback!

**Gallery Shot List:**
1. Hero + Live Playground in Light Mode (default) showing `ADR-002` superseding `ADR-001` with line numbers.
2. Interactive `--as-of 2026-09-01` time-travel toggle + wikilink knowledge graph.
3. Scroll trace showing FTS5 BM25 + dense vector RRF fusion (`k=40`) and latency telemetry.
4. `merge=lines` conflict-free git sync + `gitleaks` pre-push block terminal output.
5. Local Hono + React Memory Explorer (`127.0.0.1`) + Dark Mode toggle comparison.

---

## 4. Software Directories

### 4.1 AlternativeTo

- **Name:** LocalBrain
- **URL:** `https://localbrain.iglustar.io`
- **Source Code:** `https://github.com/eeschimosu/localbrain`
- **License:** Open Source (MIT)
- **Platforms:** macOS, Linux, Self-Hosted
- **Alternative To:** Mem0, Zep, Obsidian Sync, Pinecone, LangChain Memory, Notion AI
- **Tags:** `ai-memory`, `mcp-server`, `local-first`, `markdown`, `git-sync`, `sqlite-fts5`, `open-source`
- **Description:**
  > LocalBrain is a local-first, open-source AI memory engine and Model Context Protocol (MCP) server that keeps plain Markdown files in your own git repository as the sole source of truth. Each machine maintains a disposable SQLite FTS5 + local ONNX embedding index outside git for sub-50 ms hybrid search across Claude Code, Cursor, Codex, Gemini, and T3 Code, complete with ADR supersession tracking, `--as-of` time-travel queries, a conflict-free `merge=lines` git driver, and mandatory `gitleaks` secret scanning.

### 4.2 SaaSHub

- **Name:** LocalBrain
- **Website:** `https://localbrain.iglustar.io`
- **Repository:** `https://github.com/eeschimosu/localbrain`
- **Category:** AI Developer Tools / Knowledge Management / MCP Servers
- **Open Source:** Yes (MIT)
- **Summary:**
  > Local-first, git-synced shared memory for AI coding agents. Replaces hosted vector RAG clouds with plain Markdown in git, local SQLite FTS5 + ONNX hybrid search (< 50 ms p95 at 1,000 notes), JSON-RPC 2.0 MCP server, and pre-push gitleaks secret scanning.

---

## 5. Community Posts (Tailored Drafts)

### 5.1 `r/LocalLLaMA`

**Title:**
`LocalBrain (MIT): Local-first, git-synced Markdown memory for coding agents — SQLite FTS5 + local ONNX bge-small + MCP (<30ms p50 at 1k notes)`

**Body:**
```markdown
If you run multiple local or cloud coding agents across machines (Claude Code, Codex, Cursor, Gemini, etc.), keeping shared project context synced without shipping private notes to a hosted vector DB is surprisingly annoying.

I open-sourced **LocalBrain** (MIT) to solve this with zero cloud dependencies:

- **Plain Markdown in git is canon.** Every note, ADR, preference, and task is an ordinary `.md` file with YAML frontmatter.
- **Disposable SQLite WAL index per machine (`~/.cache/localbrain/`):** Combines FTS5 BM25 (`porter unicode61`, weighted columns: filename/title/description/tags/body) with local dense embeddings fused via Reciprocal Rank Fusion (`k=40`).
- **Zero-dep default + optional local ONNX daemon:** Works out of the box on Python 3.12+ stdlib using deterministic `hashed-256` feature vectors, or install `localbrain[embeddings]` to run quantized ONNX `bge-small-en-v1.5` resident on a `0600` Unix domain socket (`localbrain embed-serve`).
- **Supersession & `--as-of` time-travel:** Notes declare `superseded_by: "[[adr-002]]"` + `valid_from`. Multi-hop chains resolve with cycle guards so agents see the active decision first instead of hallucinating deprecated architecture.
- **Multi-machine sync & secret hygiene:** Custom `merge=lines` 3-way git merge driver (drops lines either machine deleted instead of resurrecting them like `merge=union`) + built-in secret rules and `gitleaks` before every push or MCP `propose`.

**Real local benchmarks (`benchmarks/run_bench.py`, 24 warm queries/scale, `hashed-256`):**
- 100 notes: `4.29 ms` p50 / `4.69 ms` p95
- 500 notes: `15.84 ms` p50 / `18.59 ms` p95
- 1,000 notes: `29.88 ms` p50 / `38.99 ms` p95

Repo: https://github.com/eeschimosu/localbrain
Live interactive demo + read-only HTTP `/mcp` playground: https://localbrain.iglustar.io

Curious what embedding models or chunking strategies people here prefer for 1k–10k personal engineering notes!
```

---

### 5.2 `r/ClaudeAI`

**Title:**
`I built an open-source, local-first MCP memory server (LocalBrain) so Claude Code shares one git-synced Markdown brain across laptops — with supersession + gitleaks guard`

**Body:**
```markdown
One recurring frustration with Claude Code (especially when hopping between a laptop and a Linux workstation, or mixing Claude Code with Codex/Cursor): `CLAUDE.md` grows unwieldy, old architectural decisions linger in notes, and hosted memory services mean uploading private engineering context to a third-party cloud.

I just open-sourced **LocalBrain** (MIT) — a zero-dependency Python CLI + JSON-RPC 2.0 MCP server backed by plain Markdown in git:

1. **Pointer-first MCP recall (`search` → `get --lines`):** Instead of dumping huge files into Claude's context window, `search` returns compact `{ path, line, title, score, superseded_by }` pointers in ~4–30 ms locally; Claude only reads the exact lines it needs.
2. **Supersession awareness:** Mark an old ADR with `superseded_by: "[[adr-002-local-sqlite-hybrid]]"` and `valid_from: 2026-10-15`. LocalBrain promotes the new decision automatically, while `--as-of 2026-09-01` lets you inspect historical decisions.
3. **Safe agent writes (`inbox/` quarantine):** Claude can propose new learnings via MCP `propose`, which lands in `inbox/` with caller provenance and is **never indexed** until you promote it—preventing prompt-injection poisoning.
4. **Built-in secret guard:** Blocks OpenAI/Anthropic keys, GitHub PATs, AWS keys, PEM blocks, and `gitleaks:allow` bypass markers before any proposal or `git push`.

Quick config (`localbrain --root ~/brain connect --harness claude` generates this automatically):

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

- GitHub (MIT): https://github.com/eeschimosu/localbrain
- Interactive demo & docs: https://localbrain.iglustar.io

Would love feedback from anyone running multi-machine Claude Code setups!
```

---

### 5.3 `r/ObsidianMD`

**Title:**
`LocalBrain (MIT): Expose any git-synced Markdown / [[wikilink]] vault to Claude Code, Cursor & Codex via local SQLite FTS5 + MCP`

**Body:**
```markdown
If you already keep engineering notes or a personal wiki in plain Markdown with YAML frontmatter and `[[wikilinks]]`, **LocalBrain** turns that git folder into a fast, local-first MCP memory server for AI coding agents without touching your files or requiring any cloud sync service.

Key design choices built for Markdown-first workflows:
- **Zero lock-in:** Your `.md` files and `[[wikilinks]]` remain untouched in git. The SQLite FTS5 + vector index lives strictly outside your vault in `~/.cache/localbrain/`.
- **Supersession frontmatter:** Add `superseded_by: "[[new-note]]"` and `valid_from: YYYY-MM-DD` to keep old notes in your vault for history while making search automatically surface the current decision first.
- **Link graph & lint:** `localbrain index lint` flags broken `[[wikilinks]]`, dangling supersessions, and missing frontmatter; `localbrain links <page>` traverses incoming and outgoing links.
- **Line-level 3-way git sync (`merge=lines`) + conflict sidecars:** Sync across devices without `<<<<<<<` conflict markers corrupting Markdown notes, and run `gitleaks` before every push.
- **Local Web Memory Explorer:** Optional localhost-only viewer with search and wikilink graph navigation.

GitHub (MIT): https://github.com/eeschimosu/localbrain
Live interactive playground (with wikilink graph + supersession demo): https://localbrain.iglustar.io
```

---

## 6. Dev.to Launch Article Draft

```markdown
---
title: "LocalBrain: Why Plain Markdown + SQLite FTS5 + Git Beats Hosted AI Memory Clouds"
published: false
description: "How we built an open-source, sub-50 ms local-first AI memory appliance and MCP server for Claude Code, Cursor, Codex, and Gemini—with ADR supersession, conflict-free merge=lines git sync, and gitleaks protection."
tags: ai, mcp, sqlite, opensource
canonical_url: https://localbrain.iglustar.io/
---

Every AI coding agent has amnesia the moment you open a new session, switch from Claude Code to Cursor or Codex, or move from your laptop to a Linux workstation.

The default industry answer is a hosted vector database or cloud memory SaaS. For personal engineering decisions, incident postmortems, and architecture runbooks, that introduces three deal-breakers:

1. **Privacy:** You are uploading proprietary technical context to a third-party cloud.
2. **Stale truth:** Vector similarity happily retrieves an Architecture Decision Record from eight months ago that was explicitly superseded last month.
3. **Lock-in:** If you cancel or go offline, your memory disappears behind an API.

We built **[LocalBrain](https://github.com/eeschimosu/localbrain)** (MIT open source) around a different premise: **plain Markdown in your own git repository is the sole source of truth.**

## Architecture: One Store, Three Doors

LocalBrain never commits database files into your vault. Instead, every machine builds a disposable **SQLite WAL** index under `~/.cache/localbrain/<vault-hash>/index.db`:

1. **FTS5 BM25 (`porter unicode61`):** Weighted across filename (`8.0`), title (`6.0`), description (`5.0`), tags (`4.0`), and body (`1.0`).
2. **Local Dense Vectors:** Ships with a zero-dependency deterministic `hashed-256` embedder (word unigrams, bigrams, prefixes, and char 3-grams) so `localbrain` runs out of the box on Python 3.12+ stdlib. Want neural embeddings? Install `localbrain[embeddings]` and run a local quantized ONNX `bge-small-en-v1.5` daemon over a `0600` Unix domain socket (`localbrain embed-serve`).
3. **Reciprocal Rank Fusion (`k=40`) + Pointer-First Output:** Search returns compact `{ path, line, title, score, arms, superseded_by }` pointers instead of dumping kilobytes into an LLM's context window. Agents selectively call `get` with `--lines`.

## Measured Local Performance

Run `benchmarks/run_bench.py` on your own hardware (`SQLite WAL + FTS5 + hashed-256`, 24 warm queries per scale, `< 50 ms` p95 gate):

| Corpus Size | Hybrid p50 | Hybrid p95 | BM25-only p50 | Index Build |
|---|---:|---:|---:|---:|
| 100 notes | **4.29 ms** | 4.69 ms | 1.89 ms | 91.6 ms |
| 500 notes | **15.84 ms** | 18.59 ms | 4.27 ms | 509 ms |
| 1,000 notes | **29.88 ms** | 38.99 ms | 7.22 ms | 1.10 s |

## Solving Stale Decisions with Supersession & `--as-of`

When a decision changes, you don't want to delete history—you want search to know what replaced it:

```yaml
---
title: ADR-001 Hosted Vector Database for Agent Memory
status: superseded
valid_from: 2026-06-01
superseded_by: "[[adr-002-local-sqlite-hybrid]]"
---
```

When an agent queries `"hosted vector database"`, LocalBrain follows multi-hop `superseded_by` chains (with cycle guards) and promotes `ADR-002` directly above `ADR-001`. Need to audit why a system behaved a certain way last quarter? Pass `--as-of 2026-09-01` to time-travel before `ADR-002`'s `valid_from` date.

## Conflict-Free Multi-Machine Git Sync (`merge=lines`)

Standard `git merge` breaks on concurrent append-heavy notes, while `merge=union` has a nasty bug: lines deleted on one machine get silently resurrected when merging.

LocalBrain installs a custom line-level 3-way git merge driver (`localbrain sync merge-lines %O %A %B`):
- Lines present in base (`%O`) that either side deleted stay deleted.
- New lines added by either machine are preserved in order.
- Unresolvable prose conflicts never write `<<<<<<<` markers into canonical notes—the local copy is saved cleanly beside it as `<file>.conflict-<host>-<UTC-stamp>`.

## Security Boundaries Built for Untrusted Prompts

- **Symlink confinement (`confine_path`):** Rejects `..`, dot-directories (`.git`, `.env`), and symlinks resolving outside the vault root.
- **`inbox/` quarantine:** Agent proposals via MCP `propose` land in `inbox/` with caller provenance and are **never indexed** until a human promotes them.
- **Defense-in-depth secret guard:** Built-in token regexes plus `gitleaks` run on every proposal and `sync push`—and explicitly reject `gitleaks:allow` comments so an agent cannot silence the scanner.

## 60-Second Quickstart

```bash
uvx --from git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine localbrain init ~/brain
localbrain --root ~/brain search "hosted vector database"
localbrain --root ~/brain connect --harness all
```

Or add LocalBrain directly to `~/.claude.json` / `.cursor/mcp.json`:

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

Try the interactive playground and live read-only Streamable HTTP `/mcp` demo at **[localbrain.iglustar.io](https://localbrain.iglustar.io)**, or browse the MIT source at **[github.com/eeschimosu/localbrain](https://github.com/eeschimosu/localbrain)**.
```
