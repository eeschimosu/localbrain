# Contributing to LocalBrain

Thanks for your interest in contributing to LocalBrain! Plain Markdown in git, fast local retrieval, and strict security boundaries are the heart of this project.

## Prerequisites

- **Python 3.12+** (tested on Python 3.14 in CI; core engine has zero third-party dependencies)
- **Node.js 22+** and **pnpm 12+** (for Explorer, web docs/playground, lint, and E2E tests)
- **git** and optionally **gitleaks** (recommended for running secret-guard tests locally)
- Optional: `pip install "./packages/engine[embeddings]"` if working on ONNX `bge-small-en-v1.5` embeddings

## Local Setup

```bash
git clone https://github.com/eeschimosu/localbrain.git
cd localbrain
pnpm install
```

Run the Python CLI directly from source without installing globally:

```bash
PYTHONPATH=packages/engine/src python3 -m localbrain.cli --help
```

## Verification Gates

Before opening a pull request, run the full local check suite:

```bash
pnpm test          # Python unittest suite + hygiene guard + Vitest API/Worker tests
pnpm bench         # 100 / 500 / 1,000-note retrieval benchmark (< 50 ms p95 gate)
pnpm lint          # oxlint
pnpm format:check  # oxfmt
pnpm typecheck     # TypeScript 7
pnpm build         # Vite 8 Explorer + Astro 5 web app + Worker bundle
pnpm test:e2e      # Playwright E2E across desktop (1440x900) and mobile (390x844)
```

If `gitleaks` is installed locally, also run:

```bash
gitleaks detect --source .
```

## Architectural Ground Rules

Please review [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/SECURITY.md](docs/SECURITY.md) before making structural changes:

1. **Zero required Python dependencies in `packages/engine`:** The core CLI, SQLite FTS5 index, `hashed-256` embedder, git sync driver, and MCP server must run out of the box on Python 3.12+ stdlib. Heavy ML dependencies belong strictly in `[project.optional-dependencies]`.
2. **Preserve the `< 50 ms` p95 retrieval budget:** Run `pnpm bench` whenever touching indexing, FTS5 queries, vector scoring, or supersession resolution.
3. **Never weaken security boundaries:** Keep `confine_path` symlink confinement, `inbox/` quarantine, `--scope thin` filtering, localhost `Host`/`Origin` validation, and `gitleaks:allow` rejection intact.
4. **No secrets or personal data in commits or fixtures:** Use RFC 2606/5737 placeholders (`example.com`, `example.invalid`) and clearly synthetic fixtures only.

## Pull Request Process

1. Fork the repository and create a focused branch from `main`.
2. Add or update unit tests (and Playwright tests for UI changes) covering your change.
3. Ensure all CI checks (`python-engine-and-benchmarks` and `web-and-explorer`) pass cleanly.
4. Keep PR descriptions concise with clear before/after behavior and reproduction steps.

## Reporting Bugs or Suggesting Features

- Use the [Bug Report](.github/ISSUE_TEMPLATE/bug_report.yml) or [Feature Request](.github/ISSUE_TEMPLATE/feature_request.yml) issue forms.
- For security vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
