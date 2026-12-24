# LocalBrain: Directory and Backlink Dossier

> **Status:** Drafts only. Do **not** submit externally or open upstream PRs until launch approval is given.
> **Canonical URL:** `https://localbrain.iglustar.io`
> **Repository:** `https://github.com/eeschimosu/localbrain` (MIT)
> **Privacy Policy:** `https://localbrain.iglustar.io/privacy`
> **Live read-only demo MCP:** `POST https://localbrain.iglustar.io/mcp` (discovery: `/.well-known/mcp.json`, `/openapi.json`, `/llms.txt`)

Submission routes were checked on 24 December 2026. The mcp.so and PulseMCP submit pages blocked automated checks, so match the payloads below to the live forms by hand. Launch posts, the harness support table and the go / no-go gate are in [`LAUNCH_PACK.md`](LAUNCH_PACK.md).

---

## 1. Shared metadata

- **Name:** LocalBrain
- **One-liner:** Git-synced Markdown memory for coding agents, searched locally over MCP
- **Tagline:** One git-synced Markdown memory for all your coding agents
- **License:** MIT
- **Runtime:** Python 3.12+ on macOS and Linux, with no required dependencies. Optional ONNX Runtime support for `bge-small-en-v1.5`.
- **Works with:** Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf (now Devin Desktop), T3 Code
- **Transports:** `stdio` (`localbrain-mcp`) and Streamable HTTP (`localbrain mcp --http`)
- **Local MCP tools:** `search`, `get`, `links`, `recent`, `where`, `task_list`, `task_lease`, `propose`, `health`
- **Public demo tools:** `search`, `get`, `graph`

**Install:**

```bash
uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain
# or
nix profile install github:eeschimosu/localbrain && localbrain init ~/brain
```

**Benchmarks** (`benchmarks/run_bench.py`, synthetic notes, SQLite WAL + FTS5 + `hashed-256` vectors, 24 warm queries per scale, p95 must stay under 50 ms):

| Notes | Hybrid p50 | Hybrid p95 | BM25-only p50 | Index build |
|---|---:|---:|---:|---:|
| 100 | 4.30 ms | 6.30 ms | 2.76 ms | 68.9 ms |
| 500 | 12.55 ms | 18.46 ms | 5.16 ms | 317 ms |
| 1,000 | 23.03 ms | 33.09 ms | 7.93 ms | 734 ms |

**Standard client config:**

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

---

## 2. MCP directories

| Directory | Route | Needs first |
|---|---|---|
| Official MCP Registry | `mcp-publisher` CLI | PyPI release with the `mcp-name` marker |
| Glama | Claim the GitHub repository | Public repository |
| `awesome-mcp-servers` | Pull request | Glama listing and a backlink to it |
| mcp.so | Web form | Nothing |
| PulseMCP | Web form, or picked up from the official registry | Nothing |
| Smithery | Closed as far as we can tell | See 2.4 |

### 2.1 `mcp.so`

```json
{
  "name": "LocalBrain",
  "slug": "localbrain",
  "repository": "https://github.com/eeschimosu/localbrain",
  "homepage": "https://localbrain.iglustar.io",
  "privacy_url": "https://localbrain.iglustar.io/privacy",
  "license": "MIT",
  "category": "Knowledge & Memory",
  "tags": ["memory", "markdown", "git", "sqlite", "fts5", "local-first", "coding-agents"],
  "transports": ["stdio", "streamable-http"],
  "remote_demo_endpoint": "https://localbrain.iglustar.io/mcp",
  "mcp_manifest": "https://localbrain.iglustar.io/.well-known/mcp.json",
  "short_description": "Git-synced Markdown memory for coding agents, with local hybrid search that ranks current decisions above replaced ones.",
  "install_command": "uv tool install \"git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine\" && localbrain init ~/brain",
  "install_command_nix": "nix profile install github:eeschimosu/localbrain && localbrain init ~/brain"
}
```

If the form asks for a client config, use the one in section 1.

**Copy:**

> LocalBrain gives Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code one shared memory: Markdown files in your own git repo. Each machine builds its own SQLite index. In the repo's benchmark, hybrid search took 4.30 ms p50 at 100 notes, 12.55 ms at 500 and 23.03 ms at 1,000. Search ranks current decisions above the ones they replaced, and `--as-of` shows what was true on an earlier date. Notes written by agents wait in an inbox for review, and secret rules run before every proposal and sync.

### 2.2 Glama

Glama's published `glama.json` schema defines one field, `maintainers`. Everything else comes from the repository and README.

```json
{
  "$schema": "https://glama.ai/mcp/schemas/server.json",
  "maintainers": ["eeschimosu"]
}
```

- [ ] Add `glama.json` to the repository root and claim the server.
- [ ] Check that Glama lists all nine local tools.
- [ ] Add the Glama badge or link to `README.md`. The `awesome-mcp-servers` PR depends on it.

**Copy, if a description is requested:**

> Shared memory for coding agents, stored as Markdown in your own git repo. Runs locally over stdio (`localbrain-mcp`) or Streamable HTTP. Search returns short pointers with a path, line and `superseded_by`, so agents read only what they need. Hybrid p50 was 23.03 ms over 1,000 synthetic notes. No telemetry. Privacy policy: `https://localbrain.iglustar.io/privacy`.

### 2.3 Official MCP Registry

PulseMCP and other directories draw on this registry, so it is worth doing early. It accepts PyPI packages from `pypi.org` only. The package README must contain `<!-- mcp-name: io.github.eeschimosu/localbrain -->`.

**Draft `server.json`:**

```json
{
  "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
  "name": "io.github.eeschimosu/localbrain",
  "title": "LocalBrain",
  "description": "Git-synced Markdown memory for coding agents, with local search that knows what was replaced.",
  "version": "0.1.0",
  "websiteUrl": "https://localbrain.iglustar.io",
  "repository": {
    "url": "https://github.com/eeschimosu/localbrain",
    "source": "github",
    "subfolder": "packages/engine"
  },
  "packages": [
    {
      "registryType": "pypi",
      "identifier": "localbrain",
      "version": "0.1.0",
      "runtimeHint": "uvx",
      "transport": { "type": "stdio" },
      "packageArguments": [{ "type": "positional", "value": "mcp" }],
      "environmentVariables": [
        {
          "name": "LOCALBRAIN_ROOT",
          "description": "Path to your LocalBrain vault",
          "isRequired": true
        }
      ]
    }
  ]
}
```

The `mcp` argument matters: `uvx localbrain` alone starts the CLI, not the MCP server. Run `mcp-publisher validate` before `mcp-publisher publish`.

### 2.4 Smithery

**Do not schedule this one.** Smithery is now part of Arcade. Its [notice](https://smithery.ai/future) says that accounts, API keys, the CLI and the connection service stopped on 31 October 2026, and that the site remains as a public directory of curated servers. The old submission page (`smithery.ai/new`) returns 404, and we found no replacement.

Keep this metadata in case submissions reopen:

```json
{
  "displayName": "LocalBrain",
  "description": "Git-synced Markdown memory for Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code. Hybrid search p50: 4.30 ms at 100 notes, 12.55 ms at 500, 23.03 ms at 1,000.",
  "homepage": "https://localbrain.iglustar.io",
  "privacyUrl": "https://localbrain.iglustar.io/privacy",
  "repository": "https://github.com/eeschimosu/localbrain",
  "license": "MIT",
  "demoUrl": "https://localbrain.iglustar.io/mcp",
  "install": "uv tool install \"git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine\" && localbrain init ~/brain"
}
```

### 2.5 PulseMCP

```json
{
  "name": "LocalBrain",
  "url": "https://github.com/eeschimosu/localbrain",
  "website": "https://localbrain.iglustar.io",
  "privacy_policy": "https://localbrain.iglustar.io/privacy",
  "mcp_endpoint_demo": "https://localbrain.iglustar.io/mcp",
  "category": "Knowledge Base & Memory",
  "license": "MIT",
  "install_command": "uv tool install \"git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine\" && localbrain init ~/brain",
  "summary": "A local MCP server that lets Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code share one folder of Markdown notes in git. Python 3.12+, no required dependencies. Hybrid search p50: 4.30 ms at 100 notes, 12.55 ms at 500, 23.03 ms at 1,000."
}
```

Check whether PulseMCP already lists LocalBrain before submitting. If it does, claim and correct that entry.

### 2.6 `awesome-mcp-servers` PR draft

Target: [`punkpeye/awesome-mcp-servers`](https://github.com/punkpeye/awesome-mcp-servers) only. `modelcontextprotocol/servers` has retired its third-party list in favour of the official registry.

The repository's contributing guide requires a backlink to the project's Glama listing. Confirm the badge URL after Glama has assigned one.

**PR title:** `Add eeschimosu/localbrain to Knowledge & Memory`

**Entry** (Knowledge & Memory, in alphabetical order):

```markdown
- [eeschimosu/localbrain](https://github.com/eeschimosu/localbrain) [![eeschimosu/localbrain MCP server](https://glama.ai/mcp/servers/eeschimosu/localbrain/badges/score.svg)](https://glama.ai/mcp/servers/eeschimosu/localbrain) 🐍 🏠 🍎 🐧 - Shared memory for coding agents, stored as Markdown in your own git repo. Local SQLite FTS5 and vector search ranks current decisions above replaced ones, with date-based lookups and an inbox for agent-written notes.
```

**PR body:**

```markdown
Adds LocalBrain, an MIT-licensed MCP server that runs locally, to Knowledge & Memory.

- **What it does:** lets several coding agents search and propose notes in one git-synced Markdown folder
- **Tested clients:** [list only the clients checked in the launch gate, with versions]
- **Install:** `uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain`, or `nix profile install github:eeschimosu/localbrain && localbrain init ~/brain`
- **Platforms:** macOS and Linux, Python 3.12+
- **Benchmark:** hybrid p50 of 4.30 ms at 100 notes, 12.55 ms at 500 and 23.03 ms at 1,000 (synthetic notes, script in the repo)
- **Demo:** read-only endpoint at `POST https://localbrain.iglustar.io/mcp`
- **Privacy policy:** https://localbrain.iglustar.io/privacy
- **Glama backlink:** [link to the README section that contains it]

I maintain this project.
```

---

## 3. Launch platforms

The full launch copy lives in [`LAUNCH_PACK.md`](LAUNCH_PACK.md) so there is only one version to maintain.

### 3.1 Hacker News

- **Title:** `Show HN: LocalBrain – Git-synced Markdown memory for coding agents`
- **URL:** `https://localbrain.iglustar.io`
- **Repository link in the first comment:** `https://github.com/eeschimosu/localbrain`
- **Numbers to use:** 23.03 ms p50 and 33.09 ms p95 at 1,000 synthetic notes; 7.93 ms p50 with BM25 only
- **First comment:** the maintainer writes it by hand, because HN does not allow generated or AI-edited text

### 3.2 Product Hunt

- **Name:** LocalBrain
- **Tagline:** `One git-synced Markdown memory for all your coding agents`
- **Topics:** Developer Tools, Open Source, Artificial Intelligence, GitHub
- **Website:** `https://localbrain.iglustar.io`
- **Privacy:** `https://localbrain.iglustar.io/privacy`
- **Pricing:** Free, MIT
- **Description, maker comment and shot list:** [`LAUNCH_PACK.md`, section 4](LAUNCH_PACK.md#4-product-hunt)

---

## 4. Software directories

### 4.1 AlternativeTo

- **Name:** LocalBrain
- **URL:** `https://localbrain.iglustar.io`
- **Source code:** `https://github.com/eeschimosu/localbrain`
- **Privacy policy:** `https://localbrain.iglustar.io/privacy`
- **License:** Open source (MIT)
- **Platforms:** macOS, Linux, self-hosted
- **Alternative to:** Mem0, Zep
- **Tags:** `ai-memory`, `mcp-server`, `local-first`, `markdown`, `git-sync`, `sqlite`
- **Description:**

  > LocalBrain is an open-source memory for coding agents. Your notes stay as Markdown files in your own git repository. Each computer builds a local SQLite index, and agents search it through the Model Context Protocol (MCP).
  >
  > It works with Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code. When one decision replaces another, search shows the current one first and labels the old one. You can also search as of an earlier date.
  >
  > In the project's benchmark, median hybrid search time was 4.30 ms for 100 notes, 12.55 ms for 500 and 23.03 ms for 1,000. Install with `uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine"` or `nix profile install github:eeschimosu/localbrain`. Requires Python 3.12 or newer.

### 4.2 SaaSHub

- **Name:** LocalBrain
- **Website:** `https://localbrain.iglustar.io`
- **Repository:** `https://github.com/eeschimosu/localbrain`
- **Privacy policy:** `https://localbrain.iglustar.io/privacy`
- **Category:** AI developer tools, knowledge management
- **Pricing:** Free, open source (MIT)
- **Summary:**

  > Shared memory for Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code, kept as Markdown in your own git repo. Search runs on your machine: 4.30 ms p50 at 100 notes, 12.55 ms at 500 and 23.03 ms at 1,000 in the project's benchmark. Secret checks run before every sync. Install with uv or Nix on macOS and Linux.

---

## 5. Reddit

The posts for r/ClaudeAI, r/LocalLLaMA and r/cursor are in [`LAUNCH_PACK.md`, section 5](LAUNCH_PACK.md#5-reddit). Read each subreddit's current rules while logged in before posting.

### r/ObsidianMD

**Title:** `Let coding agents search a folder of Markdown and [[wikilinks]] without a sync service (MIT, local)`

```markdown
I'm the author. LocalBrain is a free command-line tool that lets coding agents search a folder of Markdown notes over MCP. It isn't an Obsidian plugin, but it reads the same kind of files: YAML frontmatter, `[[wikilinks]]` and plain Markdown.

What may be useful for a vault:

- The search index lives in `~/.cache/localbrain/`, outside your notes
- `localbrain index lint` reports links that don't resolve and missing frontmatter
- `localbrain links <page>` lists links in both directions
- `superseded_by: "[[new-note]]"` keeps an old note for history and ranks its replacement above it
- Notes suggested by an agent go to `inbox/`, which isn't searched. To accept one, move it into your notes and change `status: proposed` to `active`

What it does write: `localbrain init` adds a few config files and folders, and sync commits to git. Try it on a copy of your vault first.

It works with Claude Code, Cursor, Codex, Antigravity / Gemini, Windsurf and T3 Code, on macOS and Linux with Python 3.12+.

    uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain

Repo: https://github.com/eeschimosu/localbrain
Browser demo: https://localbrain.iglustar.io

Which frontmatter fields do you already use to mark a note as out of date?
```

---

## 6. Dev.to article draft

Edit this in the maintainer's own voice, and check DEV's current rules on AI-assisted writing before publishing.

````markdown
---
title: "What I learned building a git-synced memory for coding agents"
published: false
description: "Replaced decisions, a git merge that brings deleted lines back, and vector search with one Python function."
tags: ai, python, git, opensource
---

I use several coding agents, and they don't share a memory. I wanted one set of notes that all of them could read, in files I could open myself.

LocalBrain is the result. Notes are Markdown in a git repo. Each machine builds its own SQLite index, and agents search it through an MCP server. Here are the parts that turned out to be harder than they looked.

## Finding a note isn't enough

Suppose ADR-001 chose a hosted vector database and ADR-002 later replaced it. A search for "hosted vector database" matches ADR-001 very well. An agent that trusts the top result will bring back the design you dropped.

So the old note names its replacement:

```yaml
---
title: ADR-001 Hosted Vector Database for Agent Memory
status: superseded
valid_from: 2026-08-14
superseded_by: "[[adr-002-local-sqlite-hybrid]]"
---
```

When ADR-001 matches, LocalBrain follows the link, adds ADR-002 to the results and scores it just above the old note. This works even if ADR-002 doesn't match the search.

The dates allow the opposite question too:

```bash
localbrain --root ~/brain search "hosted vector database" --as-of 2026-09-01
```

ADR-002 only became valid in October, so this returns ADR-001 alone.

## merge=union can undo a deletion

Task lists change on more than one machine. Git has a built-in `merge=union` driver that avoids conflicts by keeping lines from both sides. That's fine for a log. It's a problem for a list you also delete from.

Start with three lines: `a`, `old-rule`, `b`. One machine deletes `old-rule`. The other adds `laptop-note` directly below it. Union gives you this:

```text
a
old-rule
laptop-note
b
```

The deleted line is back. The `merge=lines` driver also looks at the common ancestor. A line that was there originally and is missing from either side stays deleted:

```text
a
laptop-note
b
```

LocalBrain uses this driver for `MEMORY.md` and task files. Other notes go through git's normal merge. If that fails, the synced version keeps the filename and yours is saved beside it as a `.conflict-<host>-<time>` file.

## Vector search with one function

The default setup has no model to download. Each piece of text becomes 256 numbers by hashing its words, word pairs and character trigrams into buckets. Python 3.12 added `math.sumprod`, which does the comparison. A loop over every note does the rest.

Those results are combined with SQLite FTS5 keyword ranking using reciprocal rank fusion. The timings below come from 24 warm queries per size on synthetic notes:

| Notes | Hybrid p50 | Hybrid p95 | BM25-only p50 | Index build |
|---|---:|---:|---:|---:|
| 100 | 4.30 ms | 6.30 ms | 2.76 ms | 68.9 ms |
| 500 | 12.55 ms | 18.46 ms | 5.16 ms | 317 ms |
| 1,000 | 23.03 ms | 33.09 ms | 7.93 ms | 734 ms |

This measures speed, not quality. Hashed vectors won't connect synonyms, and the scan slows down as notes are added. I haven't tested past 1,000. If you need a neural model, you can supply ONNX files for `bge-small-en-v1.5`.

## Agents shouldn't approve their own notes

An agent can call `propose` to suggest a note. The file goes to `inbox/`, which search ignores. To accept it, you move the file and change `status: proposed` to `active`. An agent with full shell access could do that too, so this guards the MCP route, not your whole machine.

Secret rules run first. They also reject the comment `gitleaks:allow`. That comment tells gitleaks to skip a line, which is reasonable when a person writes it. An agent that can write notes can write it too.

Reads are limited to the vault. Paths are resolved before they're checked, so a symlink to a file elsewhere on disk is refused.

None of this solves prompt injection. A retrieved note is still untrusted text, and the server says so in its responses.

## Try it

You need Python 3.12+ on macOS or Linux:

```bash
uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain
localbrain --root ~/brain search "hosted vector database"
localbrain --root ~/brain connect --harness all
```

With Nix, use `nix profile install github:eeschimosu/localbrain && localbrain init ~/brain`.

The last command previews the config for Claude Code, Cursor, Codex, Gemini CLI, Antigravity, Windsurf and T3 Code. Use a single name instead of `all` to pick one, and add `--apply` to write it.

There's a [browser demo](https://localbrain.iglustar.io) with a [short privacy policy](https://localbrain.iglustar.io/privacy), and the [code is on GitHub](https://github.com/eeschimosu/localbrain) under the MIT licence.

Which part would you have built differently?
````

---

## 7. Backlink tracker

Fill in the live URL and date after each approved submission.

| Site | Links to | Status | Live URL | Date |
|---|---|---|---|---|
| Official MCP Registry | Site, repo | Waiting for PyPI | | |
| Glama | Repo | Draft ready | | |
| awesome-mcp-servers | Repo | Waiting for Glama | | |
| mcp.so | Site, repo, privacy | Draft ready | | |
| PulseMCP | Site, repo, privacy | Draft ready | | |
| Smithery | None | Submissions appear closed | | |
| Hacker News | Site | Maintainer to write the comment | | |
| Product Hunt | Site, repo | Images needed | | |
| AlternativeTo | Site, repo, privacy | Draft ready | | |
| SaaSHub | Site, repo, privacy | Draft ready | | |
| Reddit (4 subreddits) | Site, repo | Rules check needed | | |
| Dev.to | Site, repo, privacy | Personal edit needed | | |
