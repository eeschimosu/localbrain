# Domain, DNS & Cloudflare Routing Plan

> **Guardrail:** All Cloudflare deployment configs are staged locally and dry-run verified only. Do not purchase domains, mutate live DNS records, or publish publicly until explicitly approved.

## 1. Zero-Spend Immediate Staging Hostname

Using an already-owned Cloudflare domain with a strong developer-tool aesthetic (zero personal surname exposure on public open-source URLs):

| Role | Hostname | Backing Service | Spend |
|---|---|---|---|
| **Production & Launch Site** | `localbrain.iglustar.io` | Cloudflare Workers Static Assets (`apps/web/dist`) | $0 (already owned) |
| Legacy Staging Alias | `localbrain.anvilwolf.com` | Permanent redirect (`301`/`308`) to `localbrain.iglustar.io` | $0 |

## 2. Dedicated Domain Recommendations (For Public Launch Go)

When ready for Hacker News / Product Hunt launch, evaluate availability (never auto-buy):
1. **`localbrain.dev`** (Top pick: developer-native TLD, HTTPS-preloaded, clean CLI & docs branding)
2. **`localbrain.sh`** (Strong CLI/terminal identity, ideal for `curl -fsSL https://localbrain.sh/install | sh`)
3. **`getlocalbrain.com`** (Clear fallback if `.dev` / `.sh` are taken or premium-priced)

## 3. Cloudflare Architecture (Wrangler v4)

- **Marketing & Live Demo (`apps/web`):** Static Astro 5 bundle deployed to Cloudflare Workers Static Assets via `apps/web/cloudflare.config.ts` (`cf deploy --prebuilt`, `workersDev: false`, custom domains `localbrain.iglustar.io` and `localbrain.anvilwolf.com` redirect). Zero cold-start origin server, sub-30 ms edge TTFB globally, free-tier friendly.
- **Custom Route (added at deploy time via CLI or staging env):**
  ```bash
  # Dry-run verified locally first:
  pnpm --filter @localbrain/web build
  pnpm --filter @localbrain/web deploy:dry
  ```
- **Optional Remote Thin-Scope MCP Gateway (Phase 2, Opt-in per user):**
  - Self-hosted by users over Tailscale Serve (`tailscale serve --https=9447 http://127.0.0.1:9447`) OR Cloudflare Tunnel + Cloudflare Access SSO email-domain allowlist.
  - Enforces `--scope thin` so private directories (`private/`, `raw/`, `ledger/`) are never exposed over the network.

## 4. Caching & Security Headers

Recommended Cloudflare Transform Rules / `_headers` for `apps/web`:
- `/_astro/*`: `Cache-Control: public, max-age=31536000, immutable`
- `/*`: `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`
