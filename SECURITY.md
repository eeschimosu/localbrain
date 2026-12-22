# Security Policy

LocalBrain is built for developers storing private engineering decisions, operational runbooks, and agent memory on their own machines. We take security issues seriously—especially anything affecting path confinement, secret scanning, MCP authorization, or prompt-injection boundaries.

## Supported Versions

| Version | Supported |
|---|---|
| `0.1.x` (`main`) | Yes |

## Reporting a Vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Use **GitHub Private Vulnerability Reporting** on this repository's **Security -> Advisories -> Report a vulnerability** page:

- https://github.com/eeschimosu/localbrain/security/advisories/new

Include as much of the following as you can:

1. A clear description of the issue and affected component (`packages/engine`, `apps/explorer`, `apps/web`, `packages/cli`, or `companion/swift`).
2. Minimal reproduction steps or a proof-of-concept command/payload.
3. Expected vs. actual behavior and potential impact.

### Response Timeline

- **Acknowledgement:** Within 48 hours.
- **Triage & fix plan:** Within 5 business days for confirmed high/critical issues.
- **Disclosure:** Coordinated disclosure after a patch is released.

## Security Architecture & Scope

For detailed design guarantees—including symlink confinement (`confine_path`), `inbox/` quarantine, thin-scope directory isolation, anti-bypass `gitleaks` scanning, localhost DNS-rebinding protection, and optional Bearer token auth—see [docs/SECURITY.md](docs/SECURITY.md).

### In Scope

- Escaping `cfg.root` via path traversal, symlinks, or Unicode normalization in `localbrain` CLI, `localbrain-mcp`, or `apps/explorer`
- Bypassing `--scope thin`, `--readonly`, or `inbox/` quarantine
- Bypassing built-in secret rules or `gitleaks` pre-push / `propose` guards
- Cross-origin or DNS-rebinding attacks against localhost HTTP MCP (`127.0.0.1:9447`) or local Explorer (`127.0.0.1:4317`)
- Security issues on the live read-only demo Worker (`apps/web/src/worker/`)

### Out of Scope

- Vulnerabilities requiring arbitrary local code execution already owned by the same OS user
- Denial-of-service against the public demo site via high-volume volumetric traffic
