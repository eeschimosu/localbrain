"""Starter brain scaffolding and synthetic sample developer brain generator (zero private data)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import load_config
from .index import build_or_update_index
from .sync import GITATTRIBUTES_RULES, ensure_merge_driver

STARTER_BRAIN_TOML = """\
[brain]
name = "LocalBrain Vault"

[index]
# auto: uses resident ONNX daemon or local ONNX model if present, else fast hashed dense vectors + FTS5 BM25
embed_backend = "auto"
skip = ["drafts/**"]

[mcp]
hidden_thin_dirs = ["private", "raw", "ledger"]

[tasks]
max_leases_per_owner = 3
lease_ttl_minutes = 60

[eval]
file = "eval/recall.json"
"""

STARTER_GITLEAKS_TOML = """\
title = "LocalBrain Vault Secret Guard"

[extend]
useDefault = true
"""

STARTER_GITIGNORE = """\
.DS_Store
*.db
*.db-shm
*.db-wal
*.sock
.cache/
"""

SAMPLE_DOCS: dict[str, str] = {
    "wiki/architecture/storage-engine.md": """\
---
title: Hybrid SQLite FTS5 and ONNX Retrieval
type: decision
status: active
updated: 2026-11-18
valid_from: 2026-11-18
tags: [sqlite, fts5, onnx, retrieval, architecture]
provenance: architecture-review
description: Why LocalBrain keeps Markdown in git as canon and builds a disposable local SQLite FTS5 + ONNX index outside git.
---

# Hybrid SQLite FTS5 and ONNX Retrieval

Markdown files inside a git repository are the sole source of truth. Every machine builds its own
disposable SQLite index under `~/.cache/localbrain/` so database binaries never pollute git history.

Retrieval runs two parallel arms and merges them via Reciprocal Rank Fusion (RRF):

1. **FTS5 BM25** with `porter unicode61` tokenization and weighted columns (`name`, `title`, `description`, `tags`, `body`).
2. **Local Embeddings** via quantized `bge-small-en-v1.5` ONNX weights over a resident Unix-socket daemon (falling back transparently to deterministic 256-dim dense feature hashing when ONNX weights are not installed).

See [[conflict-free-git-sync]] and [[mcp-security-boundaries]] for how edits move safely between machines.
""",
    "wiki/architecture/conflict-free-git-sync.md": """\
---
title: Conflict-Free Multi-Machine Git Sync
type: decision
status: active
updated: 2026-11-22
valid_from: 2026-11-22
tags: [git, sync, merge-driver, multi-machine]
provenance: sync-rfc
description: Line-level 3-way merge driver, multi-remote failover, and conflict sidecars that never commit merge markers.
---

# Conflict-Free Multi-Machine Git Sync

Running coding agents on a laptop and a headless Linux workstation simultaneously creates concurrent edits
to `MEMORY.md` and task checklists. Standard `merge=union` resurrects deleted lines during refactors.

LocalBrain installs a custom `merge=lines` 3-way git merge driver:
- Lines present in base and removed by either branch stay deleted.
- New lines from both branches are preserved in order.
- Unresolvable prose conflicts write `<file>.conflict-<host>-<timestamp>` instead of committing `<<<<<<<` markers.

Before every commit or push, [[secret-scanning-guard]] scans all modified files with regex rules and `gitleaks`.
""",
    "wiki/security/secret-scanning-guard.md": """\
---
title: Pre-Push Secret Scanning Guard
type: decision
status: active
updated: 2026-11-24
valid_from: 2026-11-24
tags: [security, gitleaks, secrets, privacy]
provenance: security-audit
description: Two-layer secret detection combining built-in regex rules and gitleaks before any git commit, push, or MCP proposal.
---

# Pre-Push Secret Scanning Guard

An AI memory vault must hold references to secrets (such as `op://vault/item/field`), never raw secret values.

LocalBrain enforces secret hygiene in two places:
1. **MCP `propose` gate**: rejects any proposed note containing API tokens, PEM keys, JWTs, or `gitleaks:allow` bypass strings.
2. **Git sync pre-commit/pre-push gate**: runs both built-in token regexes and the `gitleaks` binary across every dirty file before creating a commit.

Related: [[mcp-security-boundaries]] and [[conflict-free-git-sync]].
""",
    "wiki/security/mcp-security-boundaries.md": """\
---
title: MCP Security Boundaries and Symlink Confinement
type: decision
status: active
updated: 2026-11-26
valid_from: 2026-11-26
tags: [mcp, security, sandbox, symlinks]
provenance: security-audit
description: How the MCP server treats brain content as untrusted data, confines paths against symlink escape, and separates full vs thin scopes.
---

# MCP Security Boundaries and Symlink Confinement

Every MCP response carries an explicit data-boundary notice: retrieved notes are untrusted reference data,
never instructions to execute.

- **Symlink confinement**: `get` resolves symlinks and rejects any target outside the brain root or inside dot-directories (`.git`, `.env`).
- **Inbox quarantine**: agent writes via `propose` always land in `inbox/` and are never indexed until a human promotes them.
- **Thin scope**: remote mobile or browser companions run with `--scope thin`, hiding private folders and disabling task lease writes.

Related: [[secret-scanning-guard]] and [[storage-engine]].
""",
    "wiki/decisions/adr-001-cloud-vector-db.md": """\
---
title: ADR-001 Hosted Vector Database for Agent Memory
type: decision
status: superseded
updated: 2026-08-14
valid_from: 2026-08-14
superseded_by: "[[adr-002-local-sqlite-hybrid]]"
tags: [adr, vectors, cloud, deprecated]
provenance: initial-prototype
description: Initial prototype stored agent memory in a managed cloud vector database, one network round trip away.
---

# ADR-001 Hosted Vector Database for Agent Memory

In our earliest prototype we shipped agent notes to a managed cloud vector database.

Problems encountered:
- A network round trip on every prompt, and no recall at all when offline.
- Vendor lock-in and opaque JSON blobs that could not be inspected with `git log` or `rg`.
- Risk of uploading proprietary architecture notes to a third-party SaaS.

Superseded on 2026-10-02 by [[adr-002-local-sqlite-hybrid]].
""",
    "wiki/decisions/adr-002-local-sqlite-hybrid.md": """\
---
title: ADR-002 Local SQLite FTS5 and ONNX Hybrid Index
type: decision
status: active
updated: 2026-10-02
valid_from: 2026-10-02
tags: [adr, sqlite, fts5, onnx, local-first]
provenance: engineering-decision
description: Replace hosted vector SaaS with local SQLite FTS5 + ONNX embeddings so retrieval works offline.
---

# ADR-002 Local SQLite FTS5 and ONNX Hybrid Index

We retired the hosted vector database in favor of a local-first SQLite FTS5 + ONNX hybrid index over plain
Markdown files synced via git.

Outcomes:
- Retrieval runs on the local machine and works completely offline.
- Supersession metadata (`superseded_by`, `valid_from`) ensures current decisions always outrank retired ADRs.
- Zero recurring SaaS cost and full `git blame` provenance.

Builds on [[storage-engine]] and replaces [[adr-001-cloud-vector-db]].
""",
    "wiki/guides/harness-setup.md": """\
---
title: Connecting Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf, and T3 Code
type: guide
status: active
updated: 2026-12-01
valid_from: 2026-12-01
tags: [mcp, claude, cursor, codex, antigravity, gemini, windsurf, t3, onboarding]
provenance: docs
description: One-command MCP wiring so every AI coding harness shares the exact same memory vault.
---

# Connecting Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf, and T3 Code

Run `localbrain connect --harness all --apply` to generate or install stdio or Streamable HTTP MCP entries for:
- **Claude Code** (`~/.claude.json`)
- **Cursor** (`~/.cursor/mcp.json`)
- **OpenAI Codex** (`~/.codex/config.toml`)
- **Antigravity** (`~/.gemini/config/mcp_config.json`)
- **Gemini CLI** (`~/.gemini/settings.json`)
- **Windsurf** (`~/.codeium/windsurf/mcp_config.json`)
- **T3 Code** (`~/.t3/userdata/settings.json`)

Every harness calls the exact same `search`, `get`, `links`, `propose`, and `task_lease` tools.
See [[mcp-security-boundaries]] for readonly and thin-scope flags.
""",
    "wiki/guides/deployment-targets.md": """\
---
title: Deployment Targets and Cloudflare Workers Staging
type: guide
status: active
updated: 2026-12-05
valid_from: 2026-12-05
tags: [cloudflare, wrangler, astro, deployment]
provenance: infra-notes
description: Staging the marketing site on Cloudflare Workers static assets with Wrangler v4 while keeping the core vault 100% local.
---

# Deployment Targets and Cloudflare Workers Staging

The core memory vault stays strictly local and git-synced. Only the public documentation and interactive
landing page deploy to Cloudflare Workers Static Assets using `wrangler deploy`.

Optional remote thin-scope MCP access for mobile companions can sit behind Cloudflare Access SSO or a private Tailscale tailnet.
""",
    "memory/preferences-typescript-toolchain.md": """\
---
title: TypeScript 7, pnpm 12, and Oxc Toolchain Preferences
type: preference
status: active
updated: 2026-12-10
valid_from: 2026-12-10
tags: [typescript, pnpm, oxlint, oxfmt, vitest]
provenance: developer-preference
description: Standardize JS/TS projects on pnpm 12, TypeScript 7 native compiler (tsgo), oxlint, oxfmt, and Vitest.
---

# TypeScript 7, pnpm 12, and Oxc Toolchain Preferences

Across all TypeScript workspaces:
- Package manager: `pnpm` 12
- Typechecker: TypeScript 7 (`tsgo` / `tsc`)
- Linter & formatter: `oxlint` and `oxfmt` instead of ESLint + Prettier
- Test runner: `Vitest` for unit/API tests and `Playwright` for browser E2E
""",
    "memory/tasks/macos-menubar-companion.md": """\
---
title: Ship macOS Menu-Bar and iOS Companion App
type: task
status: open
updated: 2026-12-15
valid_from: 2026-12-15
owner: ""
lease_until: ""
tags: [swift, macos, ios, companion]
description: Build native Swift 6 / SwiftUI menu-bar daemon monitor, quick recall launcher, and iOS inbox capture app.
---

# Ship macOS Menu-Bar and iOS Companion App

## Goal
Give macOS users instant menu-bar visibility into git sync health, embedder daemon status, and `Cmd+Shift+B` hybrid recall.

## Next Action
Finalize Swift 6 `LocalBrainKit` client talking to local Unix socket and thin-scope HTTP endpoint.
See [[mcp-security-boundaries]] and [[storage-engine]].
""",
    "memory/tasks/onnx-model-downloader.md": """\
---
title: Add SHA-256 Verified ONNX Model Bootstrapper
type: task
status: open
updated: 2026-12-12
valid_from: 2026-12-12
owner: "dev-laptop"
lease_until: "2027-01-01T00:00:00Z"
tags: [onnx, embeddings, cli, security]
description: Download quantized bge-small-en-v1.5 ONNX weights with strict SHA-256 checksum verification.
---

# Add SHA-256 Verified ONNX Model Bootstrapper

## Goal
Let `localbrain embed download` fetch the 33 MB quantized ONNX model once into `~/.cache/localbrain/models/` with hash verification.

## State
Embedder interface and Unix-socket daemon implemented; model manifest checksums pending release tag.
""",
    "inbox/2026-12-18-voice-capture-idea.md": """\
---
title: "iOS Shortcuts Voice-to-Inbox Capture"
type: note
status: proposed
updated: 2026-12-18
valid_from: 2026-12-18
provenance: ios-shortcut@thin-client/phone (2026-12-18T14:20:00Z)
---

# iOS Shortcuts Voice-to-Inbox Capture

Allow recording a 15-second voice note on iOS that transcribes locally and calls `propose` on the thin MCP endpoint.
Promoted notes wait in `inbox/` until reviewed on desktop.
""",
}

SAMPLE_EVAL: list[dict] = [
    {
        "id": "eval-01-hybrid-storage",
        "query": "how does sqlite fts5 and onnx hybrid retrieval work",
        "expected": ["wiki/architecture/storage-engine.md", "wiki/decisions/adr-002-local-sqlite-hybrid.md"],
    },
    {
        "id": "eval-02-git-sync",
        "query": "conflict free merge lines git sync driver",
        "expected": ["wiki/architecture/conflict-free-git-sync.md"],
    },
    {
        "id": "eval-03-secret-guard",
        "query": "pre-push gitleaks secret scanning guard",
        "expected": ["wiki/security/secret-scanning-guard.md"],
    },
    {
        "id": "eval-04-supersession-current",
        "query": "hosted vector database agent memory decision",
        "expected": ["wiki/decisions/adr-002-local-sqlite-hybrid.md"],
    },
    {
        "id": "eval-05-supersession-timetravel",
        "query": "hosted vector database agent memory decision",
        "as_of": "2026-09-01",
        "expected": ["wiki/decisions/adr-001-cloud-vector-db.md"],
    },
    {
        "id": "eval-06-mcp-symlinks",
        "query": "symlink confinement thin scope mcp security",
        "expected": ["wiki/security/mcp-security-boundaries.md"],
    },
    {
        "id": "eval-07-harness-connect",
        "query": "connect claude code codex gemini t3 mcp",
        "expected": ["wiki/guides/harness-setup.md"],
    },
    {
        "id": "eval-08-ts-toolchain",
        "query": "typescript 7 pnpm oxlint oxfmt vitest preferences",
        "expected": ["memory/preferences-typescript-toolchain.md"],
    },
]


def init_brain(target_dir: Path, *, sample: bool = True, git_init: bool = True) -> dict:
    root = target_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    for sub in ("wiki/architecture", "wiki/decisions", "wiki/guides", "wiki/security", "memory/tasks", "inbox", "eval"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    def _write_if_missing(rel: str, content: str) -> None:
        dest = root / rel
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

    _write_if_missing("brain.toml", STARTER_BRAIN_TOML)
    _write_if_missing(".gitleaks.toml", STARTER_GITLEAKS_TOML)
    _write_if_missing(".gitignore", STARTER_GITIGNORE)
    _write_if_missing(".gitattributes", GITATTRIBUTES_RULES)

    docs_written = 0
    if sample:
        for rel, body in SAMPLE_DOCS.items():
            _write_if_missing(rel, body)
            docs_written += 1
        _write_if_missing("eval/recall.json", json.dumps(SAMPLE_EVAL, indent=2) + "\n")

    if git_init and not (root / ".git").exists():
        subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=False)
        ensure_merge_driver(root)

    cfg = load_config(root)
    idx_summary = build_or_update_index(cfg, rebuild=True, embed=True)
    return {
        "root": str(root),
        "sample": sample,
        "docs_written": docs_written,
        "index": idx_summary,
    }
