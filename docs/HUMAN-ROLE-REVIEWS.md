# Live E2E & Human-Role Reviews

All tests, benchmarks, CLI journeys, MCP stdio calls, and Playwright browser checks were executed live against the real LocalBrain codebase on desktop (`1440x900`) and mobile (`390x844`) viewports.

## Role 1: First-Time Developer Trying 1-Command Install

**Goal:** Initialize a working vault with one command, search notes, verify recall latency, and inspect MCP configs.

**Observed Journey:**
1. Ran `node packages/cli/bin/localbrain.mjs init /tmp/lb-role1 --json` -> created `brain.toml`, `.gitattributes`, `.gitleaks.toml`, 12 starter notes, git repo, and indexed 11 docs in under 150 ms.
2. Ran `localbrain --root /tmp/lb-role1 search "hosted vector database"` -> returned `ADR-002 Local SQLite FTS5 and ONNX Hybrid Index` #1 (`bm25+vec+successor`) in **4.05 ms**, with `ADR-001` clearly marked `[SUPERSEDED by wiki/decisions/adr-002-local-sqlite-hybrid.md]`.
3. Ran `localbrain --root /tmp/lb-role1 eval --json` -> **100% hit@1 (8/8)**, **100% hit@3 (8/8)**, **p50 = 3.75 ms**, **p95 = 4.02 ms** (`within_budget: true`).
4. Ran `localbrain --root /tmp/lb-role1 connect --harness all --json` -> emitted valid MCP configurations for `claude`, `codex`, `gemini`, and `t3`.

**Friction Found & Fixed:**
- **Trailing `--json` / `--root` flags:** Initially `localbrain init /tmp/lb-role1 --json` failed because `--json` and `--root` were only registered on the root parser, not subparsers. **Fix:** Added a shared `argparse` parent parser (`default=argparse.SUPPRESS`) to every subcommand in `packages/engine/src/localbrain/cli.py`, so flags work cleanly in either position.
- **Python 3.14 `argparse` `%` validation:** `help="Internal git merge=lines driver (%O %A %B)"` raised `ValueError` on Python 3.14. **Fix:** Escaped as `%%O %%A %%B` in `packages/engine/src/localbrain/cli.py`.

## Role 2: Multi-Machine AI Power User (Claude Code + Codex + Gemini + T3 Code)

**Goal:** Sync concurrent edits across two clones without merge markers, coordinate via atomic task leases, and query over MCP stdio and the local Hono + React Explorer.

**Observed Journey:**
1. Verified two-machine push/pull over a bare remote (`init-bare`) plus `merge=lines` 3-way merge: base lines deleted on one host stayed deleted while new lines from both hosts merged with zero `<<<<<<<` markers.
2. Verified atomic task leases (`acquire`, conflict rejection from second agent, `renew`, `release`).
3. Verified live JSON-RPC 2.0 MCP stdio (`initialize`, `tools/list`, `tools/call` for `search`) returned compact pointers and the explicit data-boundary notice.
4. Verified live Playwright E2E on the Hono 4 + React 19 Explorer (`1440x900` and `390x844`): live hybrid search, clickable wikilink graph, and health/eval diagnostics all rendered with 0 console errors and 0 horizontal overflow.

**Visual Issues Found & Fixed (via Playwright Screenshot Audit):**
- Explorer SVG graph had adjacent bottom labels (`adr-002-local-sqlite-hybrid` and `adr-001-cloud-vector-db`) colliding. **Fix:** Alternated label vertical offsets (`y = -15` vs `y = 22`) and shortened long slugs in `apps/explorer/src/client/components/GraphCanvas.tsx`.
- Landing page SVG graph clipped a long left-edge label and dark terminal blocks clipped long lines. **Fix:** Tightened graph radii (`rx = 158/178`), truncated labels > 20 chars, enabled `white-space: pre-wrap` on `.terminal-body`, and wrapped `.wb-hit-top` cleanly on mobile (`390x844`).

## Role 3: Privacy-Paranoid Security Reviewer

**Goal:** Attempt path traversal, symlink escape, thin-scope bypass, secret exfiltration via MCP `propose` and `sync push`, and scan the entire open-source repository for any private strings.

**Observed Journey:**
1. **Path traversal & dot-dir read:** `get ../outside-secret.txt` and `get .git/config` both raised `SecurityError` (`SECURITY_DENIED` in MCP, HTTP `403` in Hono Explorer API).
2. **Symlink escape:** Created a symlink inside `wiki/badlink.md` pointing to `/tmp/lb-outside.txt` -> blocked by canonical `Path.resolve().relative_to(root_real)` confinement.
3. **Thin-scope isolation:** Running MCP with `--scope thin` removed `task_lease` from `tools/list` and denied `get private/secret.md`.
4. **Secret guard & bypass defense:** Pasting a synthetic OpenAI key, GitHub PAT, AWS key, or `# gitleaks:allow` marker into `propose` (MCP, CLI, and Explorer UI) or `sync push` was blocked 100% of the time.
5. **Open-source privacy audit:** `packages/engine/tests/test_no_private_data.py` scanned all source, docs, config, and test files and passed with 0 private string matches.
