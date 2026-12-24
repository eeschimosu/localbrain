# LocalBrain Wave L1 Launch Pack

> **Drafts and checklists only.** Nothing here has been posted, submitted, tagged or uploaded. Every external step waits for the maintainer's explicit go.

Related files: [`SOCIAL_30D.json`](SOCIAL_30D.json) (30-day calendar, 10 vertical video scripts), [`DIRECTORIES_AND_BACKLINKS.md`](DIRECTORIES_AND_BACKLINKS.md) (listing payloads), [`RELEASE_PACK.md`](RELEASE_PACK.md) (package release procedure).

## 1. Fact sheet

All launch copy uses these facts. If one changes, change it here first.

| Fact | Value |
|---|---|
| Site | `https://localbrain.iglustar.io` |
| Privacy policy | `https://localbrain.iglustar.io/privacy` |
| Terms of use | `https://localbrain.iglustar.io/terms` |
| Repository | `https://github.com/eeschimosu/localbrain` (MIT) |
| Read-only demo MCP | `POST https://localbrain.iglustar.io/mcp` |
| Discovery | `/.well-known/mcp.json`, `/openapi.json` (OpenAPI 3.1), `/llms.txt` |
| Social card | `https://localbrain.iglustar.io/og-card.webp` (1200×630, with a PNG copy at `/og-card.png`). Rebuild with `node scripts/render-og-card.mjs` |
| Demo video | `https://localbrain.iglustar.io/samples/demo.mp4` (15 s, 1920×1080, with sound). Rebuild with `node scripts/render-launch-media.mjs` |
| Runtime | Python 3.12+, no required dependencies, macOS and Linux |
| Install (uv) | `uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain` |
| Install (Nix) | `nix profile install github:eeschimosu/localbrain && localbrain init ~/brain` |

### Benchmarks

`benchmarks/run_bench.py`: synthetic notes, SQLite WAL + FTS5 + `hashed-256` vectors compared with `math.sumprod`, 24 warm queries per scale. The script fails if hybrid p95 reaches 50 ms.

| Notes | Hybrid p50 | Hybrid p95 | BM25-only p50 | Index build |
|---|---:|---:|---:|---:|
| 100 | 4.30 ms | 6.30 ms | 2.76 ms | 68.9 ms |
| 500 | 12.55 ms | 18.46 ms | 5.16 ms | 317 ms |
| 1,000 | 23.03 ms | 33.09 ms | 7.93 ms | 734 ms |

These are `hashed-256` numbers. There is no published ONNX benchmark, so never attach them to ONNX. The hosted demo is a separate TypeScript implementation over 11 synthetic notes, and the site's "Time it on your device" card runs a JavaScript port in the visitor's browser. Never quote either one's timings as engine timings.

### Harness support

`localbrain connect --harness <name>` previews the config. Adding `--apply` writes it and keeps a `.bak` of any existing file.

| Harness | `--harness` | File written |
|---|---|---|
| Claude Code | `claude` | `~/.claude.json` |
| Cursor | `cursor` | `~/.cursor/mcp.json` |
| Codex | `codex` | `~/.codex/config.toml` |
| Gemini CLI | `gemini` | `~/.gemini/settings.json` |
| Antigravity | `antigravity` | `~/.gemini/config/mcp_config.json` |
| Windsurf | `windsurf` | `~/.codeium/windsurf/mcp_config.json` |
| T3 Code | `t3` | `~/.t3/userdata/settings.json` |

Windsurf was renamed Devin Desktop in June 2026. Its current docs list `~/.config/devin/mcp_config.json` for the Devin agent, so check which file the installed version reads before claiming one-command setup.

### Limits to state openly

- Vector search is a linear scan in Python. Latency grows with the vault, and nothing above 1,000 notes has been benchmarked.
- The default `hashed-256` vectors match words, word pairs and character trigrams. They are not a neural model. ONNX `bge-small-en-v1.5` is optional, and you supply the model files.
- Built-in secret rules always run. The `gitleaks` pass runs when the binary is on `PATH`; the Nix package bundles it.
- Secret checks run in `propose` and `localbrain sync push`. A plain `git push` skips them.
- Accepting a proposal is manual: move the file out of `inbox/` and change `status: proposed` to `active`. An agent with shell access could do the same.
- `merge=lines` applies to `MEMORY.md` and task files by default. Other notes use git's normal merge, with a sidecar file on conflict.
- Task leases use a local file lock. Across machines they are only as fresh as the last sync.
- Native Windows is unsupported because leases use `fcntl`.

## 2. Go / no-go gate

- [x] Benchmark figures match everywhere (`README.md`, `apps/web`, `docs/ARCHITECTURE.md`, `docs/LAUNCH_PACK.md`, `docs/DIRECTORIES_AND_BACKLINKS.md`, `docs/SOCIAL_30D.json`).
- [ ] Both install commands work on a clean macOS machine and a clean Linux machine.
- [x] The Wave L1 `connect` change (Antigravity, Windsurf, and `--apply` for Codex) is on public `main` (`d1ee2e2`). The install commands fetch from there.
- [ ] Each harness in the table above has listed the tools and answered one `search`. Record the date and version; cut any that fail.
- [ ] `/`, `/privacy`, `/terms`, `/.well-known/mcp.json`, `/openapi.json` and `/llms.txt` return 200, and `POST /mcp` answers `tools/list`.
- [ ] CI is green on the release commit.
- [ ] The maintainer has the day free to answer comments.
- [ ] Each community's current rules have been read while logged in. Reddit's rules pages could not be checked for this draft.

Suggested order: Show HN on day 1, X thread on day 2, r/ClaudeAI on day 4, r/LocalLLaMA on day 9, Product Hunt on day 11, r/cursor on day 16. Do not post to several subreddits on the same day.

## 3. Show HN

> **Rewrite this by hand before posting.** The [HN guidelines](https://news.ycombinator.com/newsguidelines.html) say not to post generated or AI-edited text. Treat the comment below as a list of facts to cover in your own words. The [Show HN rules](https://news.ycombinator.com/showhn.html) also forbid asking friends for upvotes or comments.

**Title:** `Show HN: LocalBrain – Git-synced Markdown memory for coding agents`

**URL:** `https://localbrain.iglustar.io`

**First comment (source material):**

```text
I use several coding agents on more than one machine. Each has its own memory, and none of them knows when a decision has been replaced. LocalBrain is my attempt at one memory they can all read: a folder of Markdown in a git repo, a local SQLite index, and an MCP server.

Three parts took the most thought.

1. Replaced decisions. A note can say superseded_by: "[[adr-002]]". If a search matches the old note, its replacement is ranked above it. With --as-of 2026-09-01, notes that weren't valid yet are left out, so you see what was true on that date.

2. Merging. Git's merge=union suits append-only files, but it can bring back a line you deleted when the other machine edited nearby. I wrote a small 3-way driver, merge=lines: if either side deleted a base line, it stays deleted, and new lines from both sides are kept.

3. Agents writing to memory. A proposed note goes to inbox/, which isn't indexed. To promote it, you move the file and change its status from proposed to active. Secret rules run before a proposal is saved and before a sync is pushed. A line containing gitleaks:allow is rejected, because an agent could write that marker itself.

Search is FTS5 BM25 plus a vector pass, joined with reciprocal rank fusion. The default vectors are hashed features, not a neural model. You can supply bge-small ONNX files instead.

On my benchmark of 1,000 synthetic notes: 23.03 ms p50 and 33.09 ms p95 with the hashed vectors. BM25 alone is 7.93 ms p50. The vector pass is a linear scan in Python, so it will slow down as a vault grows. I haven't measured past 1,000 notes.

It needs Python 3.12+ and has no required dependencies. macOS and Linux only. MIT.

The site has a playground with no signup, plus a read-only MCP endpoint you can curl. I'd most like to hear where the supersession model breaks for your notes.
```

**Prepared answers (facts, not scripts):**

| Likely question | Facts |
|---|---|
| Why not just `CLAUDE.md`? | Keep it for standing instructions. LocalBrain is for notes too numerous to load into every session. |
| Why not grep? | Grep has no ranking and does not know that a note was replaced. For a small folder, grep may be enough. |
| Why not sqlite-vec? | A plain linear scan keeps the install dependency-free and stays under 50 ms p95 at 1,000 notes. Larger vaults may justify an extension. |
| Are hashed vectors semantic? | Only through shared words and character fragments. They will not link unrelated synonyms. |
| Is prompt injection solved? | No. Quarantine and read confinement reduce the risk. Retrieved notes are still untrusted text. |

## 4. Product Hunt

- **Name:** LocalBrain
- **Tagline:** `One git-synced Markdown memory for all your coding agents`
- **Topics:** Developer Tools, Open Source, Artificial Intelligence, GitHub
- **Links:** `https://localbrain.iglustar.io`, `https://github.com/eeschimosu/localbrain`
- **Pricing:** Free, MIT

**Description:**

> Keep decisions and notes as Markdown in your own git repo. LocalBrain indexes them on your machine and serves them over MCP to Claude Code, Cursor, Codex and more. It ranks current decisions above replaced ones and scans for secrets before every sync.

**Maker comment:**

```text
Hi Product Hunt! LocalBrain gives your coding agents one shared memory that you can open in a text editor.

Your notes are Markdown files in a git repo you control. Each machine builds its own SQLite index, and agents search it through MCP. No account, no hosted database, no telemetry.

What it does:
• Ranks the current decision above the one it replaced, and lets you search as of an earlier date
• Merges task lists edited on two machines without bringing deleted lines back
• Holds notes written by agents in an inbox until you approve them
• Checks for API keys before anything is pushed

A hybrid search over 1,000 synthetic notes took 23.03 ms at the median in the repo's benchmark, which you can run yourself.

It's a command-line tool for macOS and Linux, and it needs Python 3.12+. The playground on the site works without installing anything.

Which agent would you connect first?
```

**Gallery** (1270×760 WebP, real captures only, in [`launch-gallery/`](launch-gallery/README.md)):

1. `01-current-decision-first.webp`: `localbrain --root ~/brain search "hosted vector database" --k 2`. ADR-002 is first; ADR-001 shows `[SUPERSEDED by …]`. Caption: "The current decision comes first."
2. `02-time-travel.webp`: the same search with `--as-of 2026-09-01`, returning only ADR-001. Caption: "See what was true in September."
3. `03-deleted-lines-stay-deleted.webp`: `union` output with `old-deploy.sh` still present, `merge=lines` output without it. Caption: "Deleted lines stay deleted."
4. `04-secret-guard.webp`: `localbrain propose` refused with `gitleaks-allow-bypass@L12`. Caption: "Agents can't switch off the scanner."
5. `05-explorer.webp`: the local Explorer's link graph for the sample vault. Caption: "Browse the files your agents read."

Still to capture, if wanted: the site playground in light mode. Caption: "Try it without installing."

## 5. Reddit

Disclose authorship in every post, answer comments for the first few hours, and do not cross-post the same text. Choose the flair the subreddit requires.

### r/ClaudeAI: keeping context small

**Title:** `I made an open-source MCP memory server that returns pointers first, so Claude reads only the lines it needs`

```markdown
I'm the author. It's MIT licensed and free.

I wanted Claude Code to find old decisions without loading a whole notes folder. LocalBrain keeps notes as Markdown in your git repo and gives Claude two main tools:

- `search` returns a path, line number, title, short snippet and `superseded_by`
- `get` reads a file, or only a range such as lines 1-40

This doesn't help much with tiny notes. In the 11-note sample vault, one four-hit search is 2,477 bytes of compact JSON, and the four full notes are 3,771 bytes. The gap grows with longer notes, because a hit stays roughly the same size.

If a decision has been replaced, Claude gets the replacement first and the old one marked as superseded.

Claude can also suggest notes with `propose`. They go to `inbox/`, which isn't searched. To accept one, move the file into `wiki/` and change `status: proposed` to `active`.

Setup:

    uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine"
    localbrain init ~/brain
    localbrain --root ~/brain connect --harness claude          # preview
    localbrain --root ~/brain connect --harness claude --apply  # write ~/.claude.json, with a .bak

Repo: https://github.com/eeschimosu/localbrain
Demo: https://localbrain.iglustar.io

How do you split things between CLAUDE.md and longer-lived notes?
```

### r/LocalLLaMA: retrieval without a model

**Title:** `Hybrid note search with no embedding model: FTS5 + 256-dim hashed vectors, 23 ms p50 at 1,000 notes (MIT)`

```markdown
Author here. LocalBrain is a local MCP memory server for coding agents. This post is about its retrieval, because the default setup uses no neural model at all.

**How it works**

- SQLite FTS5 BM25, with separate weights for filename, title, description, tags and body
- 256-dim signed feature hashing over words, word pairs, 4-character prefixes and character trigrams
- Similarity by linear scan, using Python 3.12's `math.sumprod`
- Reciprocal rank fusion with k=40, BM25 weighted 1.35 and vectors 1.00

**Benchmark** (synthetic notes, 24 warm queries per size)

| Notes | Hybrid p50 | Hybrid p95 | BM25-only p50 | Index build |
|---|---|---|---|---|
| 100 | 4.30 ms | 6.30 ms | 2.76 ms | 68.9 ms |
| 500 | 12.55 ms | 18.46 ms | 5.16 ms | 317 ms |
| 1,000 | 23.03 ms | 33.09 ms | 7.93 ms | 734 ms |

**What this doesn't show**

- It measures speed, not retrieval quality
- Hashed vectors catch shared word fragments, not synonyms
- It's a linear scan, and I haven't tested past 1,000 notes

You can swap in `bge-small-en-v1.5` through ONNX Runtime if you supply the model files. It can stay loaded behind a Unix socket. I haven't published numbers for that path.

Code and benchmark: https://github.com/eeschimosu/localbrain

If you've compared hashed features with a small embedding model on short technical notes, how big was the recall gap?
```

### r/cursor: one memory across editors

**Title:** `Sharing one set of project decisions between Cursor and other agents (open source, local, MCP)`

```markdown
I'm the author of this one. It's free and MIT licensed.

Cursor rules work well for instructions that should always apply. I wanted something for the longer tail: why we dropped a library, what replaced an old design, what's half finished. I also wanted other agents to read the same notes.

LocalBrain stores those as Markdown in a git repo and exposes them as MCP tools. For Cursor:

    localbrain --root ~/brain connect --harness cursor          # preview
    localbrain --root ~/brain connect --harness cursor --apply  # write ~/.cursor/mcp.json, with a .bak

Then ask something like "search the brain for why we moved off the hosted vector database". In the sample vault, the search returns ADR-002 first, with ADR-001 marked as superseded.

The same command covers Claude Code, Codex, Gemini CLI, Antigravity, Windsurf and T3 Code.

It runs on macOS and Linux with Python 3.12+. Search is local.

Repo: https://github.com/eeschimosu/localbrain
Browser demo: https://localbrain.iglustar.io

What do you keep in Cursor rules, and what do you keep somewhere else?
```

## 6. X thread

Seven posts, each under 280 characters with links counted as 23. Use real captures, with a font readable on a phone.

**1/7**

```text
My coding agents kept finding decisions we'd already replaced.

So I built LocalBrain: Markdown notes in your own git repo, searched locally, shared with every agent over MCP.

When ADR-002 replaces ADR-001, agents see ADR-002 first.
```

*Visual: 12 s terminal capture of `localbrain --root ~/brain search "hosted vector database"`. Hold on the `[SUPERSEDED by …]` tag.*

**2/7**

```text
Old decisions aren't deleted. You can search as of a date:

localbrain search "hosted vector database" --as-of 2026-09-01

ADR-002 wasn't valid until October, so only ADR-001 comes back. Handy when you're asking why old code looks the way it does.
```

*Visual: the same search with and without `--as-of`, stacked. Highlight 4 hits against 1 hit.*

**3/7**

```text
Two machines edit one task list. You delete a line on one and add a line beside it on the other.

git's merge=union brings the deleted line back.

merge=lines checks the common ancestor: deleted stays deleted, and the new line is kept.
```

*Visual: three panes, `base`, `merge=union` and `merge=lines`. Mark `old-rule` in red in the union pane.*

**4/7**

```text
gitleaks skips any line marked gitleaks:allow.

That's fine when a person writes it. It's a hole when an agent can.

LocalBrain treats the marker itself as a finding and refuses the note.
```

*Visual: `localbrain propose` failing with `gitleaks-allow-bypass@L12`, then `echo $?` printing `3`.*

**5/7**

```text
Hybrid search on 1,000 synthetic notes:

23.03 ms p50
33.09 ms p95

SQLite FTS5 plus 256-dim hashed vectors, compared with Python's math.sumprod. No vector database, no required dependencies.

It's a linear scan, so test it on your own vault.
```

*Visual: `run_bench.py` JSON output, scrolled to the 1,000-note block. The numbers on screen will differ slightly from the post; say so in a reply.*

**6/7**

```text
Agents can suggest notes, but they don't go straight into memory.

Proposals land in inbox/ and stay out of search until you promote them. Reads can't leave the vault either: a symlink pointing outside it is refused.
```

*Visual: file tree with one note in `inbox/`, then `localbrain get wiki/leak.md` printing `symlink escape blocked`.*

**7/7**

```text
MIT licensed, macOS and Linux, Python 3.12+.

Works with Claude Code, Cursor, Codex, Gemini, Antigravity, Windsurf and T3 Code.

Try it in the browser: https://localbrain.iglustar.io
Code: https://github.com/eeschimosu/localbrain
```

*Visual: site playground in light mode with ADR-002 selected.*

## 7. PyPI and Homebrew `v0.1.0` checklist

Full commands are in [`RELEASE_PACK.md`](RELEASE_PACK.md). As of 24 December 2026, `localbrain` is not on PyPI, and the formula still has a placeholder checksum.

### Local verification

- [x] `uv build packages/engine` produces an sdist and a wheel. The first verified build was 50 KB / 48 KB. A clean build after the audit commit (`e267c99`) is 62 KB / 57 KB. Quote the size of the build you ship.
- [x] `uvx twine check` passes on the sdist.
- [x] The built wheel runs in isolation: `localbrain --version` prints `localbrain 0.1.0`, and `localbrain-mcp --help` works.
- [ ] `packaging/homebrew/localbrain.rb` has been installed and tested with `brew`. No run is on record.

### PyPI, after the go

- [ ] Confirm that the name `localbrain` is still free.
- [ ] Set up PyPI Trusted Publishing for the repository, or use a project-scoped token.
- [ ] Add `<!-- mcp-name: io.github.eeschimosu/localbrain -->` to `packages/engine/README.md`. The official MCP Registry checks for it, and it must be in the uploaded release.
- [ ] Build from a clean `main`, then run `uvx twine check dist/*`.
- [ ] Upload to TestPyPI and install from there.
- [ ] Upload to PyPI, then run `uvx localbrain --version` on a clean machine.
- [ ] Only then change public install commands to `uv tool install localbrain`.

### GitHub Release, after the go

- [ ] Tag `v0.1.0` on the exact commit that produced the PyPI files.
- [ ] Create the release and attach the same sdist and wheel.
- [ ] Include the benchmark table and the limits from section 1 in the notes.

### Homebrew tap, after the tag exists

- [ ] Compute the SHA-256 of the `v0.1.0` source tarball.
- [ ] Replace `REPLACE_WITH_RELEASE_TARBALL_SHA256` in `packaging/homebrew/localbrain.rb`.
- [ ] Copy it to `Formula/localbrain.rb` in `eeschimosu/homebrew-tap`.
- [ ] Run `brew audit --strict`, `brew install --build-from-source` and `brew test` on `eeschimosu/tap/localbrain`.
- [ ] Publish `brew install eeschimosu/tap/localbrain` in the README only after all three pass.

## 8. Domain flip and integrations checklist

Use this to move from `localbrain.iglustar.io` to a dedicated domain. `getlocalbrain.com` is the example below; `localbrain.dev` works the same way. Availability has not been checked, and buying a domain needs the maintainer's approval.

`SITE_URL` drives most of the switch, but not all of it. A test build with `SITE_URL` set changed the canonical and Open Graph URLs. The old host remained in the privacy page text and in the static `llms.txt`, `robots.txt` and `sitemap.xml`.

### Before the flip

- [ ] Add the new zone to the Cloudflare account that hosts the Worker.
- [ ] Add the new host to `domains` in **both** `apps/web/cloudflare.config.ts` and `apps/web/scripts/build-cf-output.mjs`. Keep the old hosts so existing links work.
- [ ] Add the Worker variable to `env` in both files:

  ```ts
  SITE_URL: { type: "text", value: "https://getlocalbrain.com" },
  ```

- [ ] Change `DEFAULT_SITE_URL` in `apps/web/src/config/site.ts` and the fallback in `apps/web/astro.config.mjs`.
- [ ] In `apps/web/src/worker/index.ts`, extend the legacy-host redirect to include `localbrain.iglustar.io`. It currently matches only the older alias.
- [x] `/privacy`, `/terms` and their `/*` paths are in `runWorkerFirst` in both config files, so the old host can redirect those pages. Keep them there.
- [ ] Replace the host in `apps/web/src/pages/privacy.astro`, `terms.astro` and in `llms.txt`, `robots.txt` and `sitemap.xml` under `apps/web/public/`.
- [ ] Change the URL printed on the social card in `scripts/render-og-card.mjs` and rebuild it.
- [ ] Update the expected host in `apps/web/src/worker/worker.test.ts` and `e2e/localbrain.spec.ts`.

### Build and dry run

```bash
export SITE_URL=https://getlocalbrain.com
pnpm --filter @localbrain/web build
grep -rl "localbrain.iglustar.io" apps/web/dist   # expect no output
pnpm test && pnpm test:e2e
pnpm --filter @localbrain/web deploy:dry          # expect env.SITE_URL in the bindings list
```

### Deploy, after the go

- [ ] From `apps/web`, run `cf deploy --prebuilt`.
- [ ] Check the new host: `/`, `/privacy`, `/.well-known/mcp.json`, `/openapi.json`, `/llms.txt`, `/sitemap.xml`, and `tools/list` through `POST /mcp`.
- [ ] Check that the manifest's `transport.endpoint` uses the new host.
- [ ] Check the old host: `GET /` and `GET /privacy` return 301, and `POST /mcp` returns 308.
- [ ] Test the old MCP URL in each supported client. Some may not follow a 308 on POST; if one fails, serve `/mcp` directly on the old host instead of redirecting it.
- [ ] Keep the old host for at least 12 months.

**Rollback:** redeploy the previous Worker version. Redirects are sent with a one-hour cache lifetime, so some visitors may still be sent to the new host during that hour.

### Update references

- [ ] `README.md`, `packages/engine/README.md`, and `Homepage` in `packages/engine/pyproject.toml` (PyPI shows the change at the next release)
- [ ] `homepage` in `packaging/homebrew/localbrain.rb` and in the tap copy
- [ ] `.github/ISSUE_TEMPLATE/config.yml`, the repository's website field, and the GitHub Release notes
- [ ] This file, `DIRECTORIES_AND_BACKLINKS.md`, `RELEASE_PACK.md`, `DOMAIN-AND-CLOUDFLARE.md` and `SOCIAL_30D.json`
- [ ] Submit the new sitemap to Google Search Console and Bing Webmaster Tools

### Integrations, in dependency order

1. [ ] **PyPI**, with the `mcp-name` marker in the package README
2. [ ] **GitHub Release** `v0.1.0`
3. [ ] **Homebrew tap**, using the release tarball checksum
4. [ ] **Official MCP Registry**, which needs the PyPI package
5. [ ] **Glama**, then its badge or link in `README.md`
6. [ ] **`punkpeye/awesome-mcp-servers`**, which requires that Glama backlink
7. [ ] **mcp.so** and **PulseMCP**
8. [ ] **Smithery**, only if submissions reopen (see the [directory dossier](DIRECTORIES_AND_BACKLINKS.md))

After a domain change, update the website, privacy and demo endpoint URLs in every live listing.
