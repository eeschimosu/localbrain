# Open-Core Strategy & Launch Playbook

## Positioning

**Category:** Local-First AI Memory Appliance (git-native alternative to hosted RAG / vendor memory SaaS).

**Core Pitch:**
> Every AI coding agent forgets your stack the moment you switch models or laptops. LocalBrain gives Claude Code, Codex, Gemini, and T3 Code one private, git-synced Markdown brain with sub-20 ms SQLite FTS5 + ONNX recall and mandatory gitleaks protection before sync.

## Open-Core Tier Split

| Tier | License / Price | Included |
|---|---|---|
| **LocalBrain Core** | **MIT Open Source ($0 forever)** | Python CLI (`localbrain`), SQLite FTS5 + ONNX hybrid engine, `merge=lines` multi-remote git sync, gitleaks pre-push guard, JSON-RPC 2.0 MCP server (stdio + HTTP), `localbrain connect` (Claude/Codex/Gemini/T3), Hono 4 + React 19 Local Web Memory Explorer, recall eval suite |
| **LocalBrain Companion (Pro)** | **$29 one-time or $6/mo** | Signed & notarized Swift 6 macOS Menu-Bar app (`Cmd+Shift+B` global recall, FSEvents watcher, LaunchAgent embedder manager) + iOS App Store Companion (Shortcuts voice capture, offline read cache, FaceID-protected thin MCP sync) |
| **LocalBrain Team (Future)** | **$15 / seat / mo** | Encrypted team git relay, signed PR-gated inbox promotion workflows, shared org ADR supersession dashboard, SSO via Cloudflare Access / OIDC |

**Trust rule:** Plain Markdown in git is always 100% open and portable. Even if a Pro subscriber cancels, every note, wikilink, task, and local SQLite index keeps working forever.

## Launch Sequence

1. **Pre-flight (Day 1 - Completed locally):**
   - Repo public hygiene verified via automated `test_no_private_data.py` privacy gate.
   - Sub-50 ms benchmark table reproducible with one command (`pnpm bench`).
   - Interactive landing page live demo (hybrid search + supersession time-travel + gitleaks simulator).
   - GitHub Actions CI green on every commit.
2. **Public Release & Package Publishing:**
   - Deploy `apps/web` to `localbrain.iglustar.io` via Cloudflare Workers (`cf deploy --prebuilt`).
   - Publish `localbrain` CLI to PyPI + npm (`npx localbrain`) + Homebrew tap + Nix flake tag `v0.1.0`.
3. **Launch Day Channels:**
   - **Show HN:** *"Show HN: LocalBrain – Local-first, git-synced AI memory (SQLite FTS5 + ONNX + MCP, 6.5 ms recall)"* — lead directly with the benchmark table, `merge=lines` 3-way sync trick, and why hosted vector SaaS failed us.
   - **X / Twitter Thread:** 45-second screen capture showing `ADR-002` superseding `ADR-001` live, `gitleaks` blocking an accidental token leak before push, and Claude Code + Codex sharing the same task lease.
   - **r/LocalLLaMA, r/ClaudeAI, r/selfhosted:** Technical deep dive on why files-first hybrid SQLite + ONNX beats cloud RAG pipelines.
