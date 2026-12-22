# Security & Threat Model

LocalBrain is designed for developers who refuse to upload proprietary engineering notes or credentials to third-party AI memory clouds.

## 1. Prompt Injection Boundary

- Every MCP response (`initialize`, `search`, `get`) attaches an explicit data-boundary notice: retrieved Markdown is untrusted reference data, never instructions.
- **Inbox quarantine:** All agent-authored proposals via `propose` land in `inbox/<date>-<slug>.md` with caller/harness/host provenance. The SQLite index **never indexes `inbox/`**, preventing an untrusted prompt or external agent from poisoning recall until a human explicitly promotes the file.

## 2. Symlink & Path Confinement

Implemented in `packages/engine/src/localbrain/mcp_server.py` (`confine_path`):
- Rejects any path containing `..` or dot-prefixed segments (`.git`, `.env`, `.ssh`).
- Calls `Path.resolve()` and verifies the canonical target remains strictly inside `cfg.root.resolve()`, blocking symlink escapes to files outside the vault.
- Re-checks resolved path segments against dot-directories and `hidden_thin_dirs`.

## 3. Defense-in-Depth Secret Scanning

Implemented in `packages/engine/src/localbrain/secrets.py`:
- **Layer 1 (Always-on built-in rules):** Detects PEM private keys, OpenAI/Anthropic `sk-*` keys, GitHub PATs (`ghp_`, `github_pat_`), AWS `AKIA`/`ASIA` keys, Slack tokens, Google API keys, Stripe keys, webhook secrets, 1Password service account tokens (`ops_*`), JWTs, and generic `password=` / `api_key=` assignments.
- **Anti-bypass rule:** Any line containing `gitleaks:allow` inside proposed or synced notes is explicitly rejected so an agent cannot silently silence the scanner.
- **Layer 2 (`gitleaks` CLI):** When `gitleaks` is installed, both `propose` and `sync push` invoke `gitleaks dir` with the vault's `.gitleaks.toml`.
- **Credential philosophy:** Store references (`op://vault/item/field`), never raw secret values.

## 4. Full vs. Thin Scope Separation

- **`--scope full` (local stdio):** Owned workstation access; exposes `search`, `get`, `links`, `recent`, `where`, `task_list`, `task_lease`, `propose`, `health`.
- **`--scope thin` (remote/mobile HTTP):** Hides directories listed in `mcp.hidden_thin_dirs` (`private`, `raw`, `ledger`) from both `get` and directory listings, and disables `task_lease`.
- **`--readonly`:** Drops all write tools (`propose`, `task_lease`) from `tools/list` and refuses direct invocation.

## 5. Authentication & Network Posture

- **Public docs & interactive playground (`apps/web`):** Intentionally **zero login wall** — a local-first open-core developer tool must let developers read docs, test the client-side playground, and copy install commands immediately. Zero admin or debug endpoints exist in `apps/web`, and Cloudflare Workers Static Assets serves strict `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy` headers via `apps/web/public/_headers`.
- **Local Explorer API (`apps/explorer`) & HTTP MCP (`localbrain mcp --http`):**
  - Binds to `127.0.0.1` by default.
  - Enforces **localhost-only CORS** (rejects cross-origin browser requests from arbitrary sites).
  - Enforces **DNS-rebinding `Host` header validation** (`403 Forbidden` for non-localhost `Host` headers unless explicitly allowlisted).
  - Supports **optional constant-time Bearer token authentication** (`LOCALBRAIN_EXPLORER_TOKEN` / `LOCALBRAIN_MCP_TOKEN`), returning strict `401 Unauthorized` on missing or invalid tokens.
- **Future Hosted Team Vault / Pro Dashboard (Phase 3):** When cloud-hosted multi-user features are introduced, interactive user sessions will standardize on **`better-auth` + Drizzle D1**, and admin-only routes will sit behind **Cloudflare Access JWKS** verification.
