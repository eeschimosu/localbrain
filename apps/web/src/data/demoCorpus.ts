import engineSnapshots from "./engineSnapshots.json" with { type: "json" };

export interface EngineSnapshotHit {
  path: string;
  line: number | null;
  title: string;
  scope: string;
  updated: string;
  score: number;
  arms: string[];
  superseded_by: string | null;
  snippet: string;
}

export interface EngineSnapshot {
  query: string;
  mode: "hybrid" | "bm25";
  as_of: string | null;
  elapsed_ms: number;
  bm25_candidates: number;
  vec_candidates: number;
  fused_candidates: number;
  hits: EngineSnapshotHit[];
}

export const ENGINE_SNAPSHOT_DATA = engineSnapshots as {
  engine_version: string;
  recorded_from: string;
  bench_p50_100_ms: number;
  bench_p50_1000_ms: number;
  snapshots: Record<string, EngineSnapshot>;
};

export function lookupEngineSnapshot(
  query: string,
  mode: "hybrid" | "bm25",
  asOf?: string,
): EngineSnapshot | null {
  const key = `${query.trim().toLowerCase()}|${mode}|${asOf ?? ""}`;
  return ENGINE_SNAPSHOT_DATA.snapshots[key] ?? null;
}

export interface DemoDoc {
  path: string;
  title: string;
  scope: "wiki" | "memory" | "tasks";
  updated: string;
  validFrom: string;
  status: "active" | "superseded" | "open";
  supersededBy?: string;
  tags: string[];
  links: string[];
  snippet: string;
  body: string;
}

export interface DemoHit {
  doc: DemoDoc;
  score: number;
  arms: string[];
  effectiveSupersededBy: string | null;
}

export const DEMO_DOCS: DemoDoc[] = [
  {
    path: "wiki/architecture/storage-engine.md",
    title: "Hybrid SQLite FTS5 and ONNX Retrieval",
    scope: "wiki",
    updated: "2026-11-18",
    validFrom: "2026-11-18",
    status: "active",
    tags: ["sqlite", "fts5", "onnx", "hybrid", "retrieval"],
    links: [
      "wiki/architecture/conflict-free-git-sync.md",
      "wiki/security/mcp-security-boundaries.md",
    ],
    snippet:
      "Markdown in git stays canon while each host builds a disposable SQLite FTS5 + ONNX index outside git.",
    body: "Markdown files inside git are the only source of truth. Retrieval fuses FTS5 BM25 with quantized bge-small-en-v1.5 ONNX vectors via Reciprocal Rank Fusion on the local machine.",
  },
  {
    path: "wiki/decisions/adr-001-cloud-vector-db.md",
    title: "ADR-001 Hosted Vector Database for Agent Memory",
    scope: "wiki",
    updated: "2026-08-14",
    validFrom: "2026-08-14",
    status: "superseded",
    supersededBy: "wiki/decisions/adr-002-local-sqlite-hybrid.md",
    tags: ["adr", "vector", "cloud", "database", "latency"],
    links: ["wiki/decisions/adr-002-local-sqlite-hybrid.md"],
    snippet:
      "Early prototype stored memory in a hosted cloud vector database, one network round trip away.",
    body: "Initial prototype sent markdown chunks to a hosted cloud vector SaaS. Retired because every prompt needed the network, and for vendor lock-in and privacy exposure.",
  },
  {
    path: "wiki/decisions/adr-002-local-sqlite-hybrid.md",
    title: "ADR-002 Local SQLite FTS5 and ONNX Hybrid Index",
    scope: "wiki",
    updated: "2026-10-02",
    validFrom: "2026-10-02",
    status: "active",
    tags: ["adr", "sqlite", "fts5", "onnx", "vector", "local-first"],
    links: ["wiki/architecture/storage-engine.md", "wiki/decisions/adr-001-cloud-vector-db.md"],
    snippet:
      "Replaced hosted vector SaaS with local SQLite FTS5 + ONNX embeddings, so retrieval works offline.",
    body: "Replaced the cloud vector database with a local SQLite FTS5 + ONNX index. Works offline, supports supersession time-travel, and needs no network round trip.",
  },
  {
    path: "wiki/architecture/conflict-free-git-sync.md",
    title: "Conflict-Free Multi-Machine Git Sync",
    scope: "wiki",
    updated: "2026-11-22",
    validFrom: "2026-11-22",
    status: "active",
    tags: ["git", "sync", "merge-lines", "multi-machine", "tailscale"],
    links: ["wiki/security/secret-scanning-guard.md"],
    snippet:
      "Custom merge=lines 3-way driver keeps deletions deleted, preserves additions from both machines, and never commits conflict markers.",
    body: "Syncs cleanly across MacBook, Linux workstation, and remote SSH boxes. Supports multi-remote failover (GitHub plus LAN/Tailscale bare repo) and conflict sidecars.",
  },
  {
    path: "wiki/security/secret-scanning-guard.md",
    title: "Pre-Push Secret Scanning Guard",
    scope: "wiki",
    updated: "2026-11-24",
    validFrom: "2026-11-24",
    status: "active",
    tags: ["security", "gitleaks", "secrets", "privacy", "pre-push"],
    links: [
      "wiki/security/mcp-security-boundaries.md",
      "wiki/architecture/conflict-free-git-sync.md",
    ],
    snippet:
      "Two-layer gitleaks + regex guard scans every proposal and dirty file before git commit or push and rejects gitleaks:allow bypasses.",
    body: "Store references like op://vault/item/key, never raw tokens. Both MCP proposals and git sync run built-in regex patterns plus gitleaks before any write leaves disk.",
  },
  {
    path: "wiki/security/mcp-security-boundaries.md",
    title: "MCP Security Boundaries and Symlink Confinement",
    scope: "wiki",
    updated: "2026-11-26",
    validFrom: "2026-11-26",
    status: "active",
    tags: ["mcp", "security", "symlinks", "sandbox", "thin-scope"],
    links: ["wiki/security/secret-scanning-guard.md", "wiki/architecture/storage-engine.md"],
    snippet:
      "Treats retrieved notes as untrusted data, blocks symlink escapes outside the vault, and quarantines agent writes in inbox/.",
    body: "Full scope runs over local stdio. Thin scope hides private folders and restricts remote mobile or browser companions to read plus quarantined inbox proposals.",
  },
  {
    path: "wiki/guides/harness-setup.md",
    title: "Connecting Claude Code, Codex, Gemini, and T3 Code",
    scope: "wiki",
    updated: "2026-12-01",
    validFrom: "2026-12-01",
    status: "active",
    tags: ["claude", "codex", "gemini", "t3", "mcp", "connect"],
    links: ["wiki/security/mcp-security-boundaries.md"],
    snippet:
      "One-command localbrain connect wires identical stdio MCP tools into every coding harness.",
    body: "Stop re-explaining your stack every time you switch agents. localbrain connect configures Claude Code, Codex, Gemini, and T3 Code to share the exact same memory store.",
  },
  {
    path: "wiki/guides/deployment-targets.md",
    title: "Deployment Targets and Cloudflare Workers Staging",
    scope: "wiki",
    updated: "2026-12-05",
    validFrom: "2026-12-05",
    status: "active",
    tags: ["cloudflare", "wrangler", "astro", "deployment"],
    links: [],
    snippet:
      "Only the public documentation and landing page deploy to Cloudflare Workers; the vault stays local and git-synced.",
    body: "The core memory vault stays strictly local. Optional remote thin-scope MCP access can sit behind Cloudflare Access SSO or a private Tailscale tailnet.",
  },
  {
    path: "memory/preferences-typescript-toolchain.md",
    title: "TypeScript 7, pnpm 12, and Oxc Toolchain Preferences",
    scope: "memory",
    updated: "2026-12-10",
    validFrom: "2026-12-10",
    status: "active",
    tags: ["typescript", "tsgo", "pnpm", "oxlint", "oxfmt", "vitest"],
    links: [],
    snippet:
      "Preferred JS/TS stack: pnpm 12, TypeScript 7 (tsgo), oxlint, oxfmt, Vite 8, Hono 4, and Vitest.",
    body: "Every workspace uses pnpm 12, TypeScript 7 native typechecking, oxlint + oxfmt in CI, and Vitest plus Playwright for end-to-end browser verification.",
  },
  {
    path: "memory/tasks/macos-menubar-companion.md",
    title: "Ship macOS Menu-Bar and iOS Companion App",
    scope: "tasks",
    updated: "2026-12-15",
    validFrom: "2026-12-15",
    status: "open",
    tags: ["swift", "swiftui", "macos", "ios", "menubar", "companion"],
    links: ["wiki/security/mcp-security-boundaries.md", "wiki/architecture/storage-engine.md"],
    snippet:
      "Native Swift 6 MenuBarExtra monitor, Cmd+Shift+B quick recall, and iOS Shortcuts inbox capture.",
    body: "Displays live git sync status, local embedder daemon health, and global quick recall on macOS alongside a thin-scope iOS inbox capture companion.",
  },
  {
    path: "memory/tasks/onnx-model-downloader.md",
    title: "Add SHA-256 Verified ONNX Model Bootstrapper",
    scope: "tasks",
    updated: "2026-12-12",
    validFrom: "2026-12-12",
    status: "open",
    tags: ["onnx", "bge-small", "sha256", "embeddings"],
    links: [],
    snippet:
      "Downloads quantized 33 MB bge-small-en-v1.5 weights into ~/.cache/localbrain/models with checksum verification.",
    body: "Zero cloud API keys required for embeddings. Downloads once, verifies SHA-256, and serves sub-10 ms query vectors over a local 0600 Unix socket.",
  },
];

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .split(" ")
    .filter((t) => t.length > 1);
}

function trigrams(text: string): Set<string> {
  const clean = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
  const out = new Set<string>();
  for (let i = 0; i <= clean.length - 3; i += 1) {
    out.add(clean.slice(i, i + 3));
  }
  return out;
}

function validOn(validFrom: string, asOf?: string): boolean {
  if (!asOf) return true;
  return validFrom <= asOf;
}

export function runDemoSearch(
  query: string,
  options: { mode: "hybrid" | "bm25"; asOf?: string } = { mode: "hybrid" },
): { hits: DemoHit[]; elapsedMs: number } {
  const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
  const q = query.trim();
  const qTokens = tokenize(q);
  const qGrams = trigrams(q);

  if (qTokens.length === 0) {
    const visible = DEMO_DOCS.filter((d) => validOn(d.validFrom, options.asOf));
    return {
      hits: visible.map((doc) => ({
        doc,
        score: 0,
        arms: [],
        effectiveSupersededBy:
          doc.supersededBy &&
          validOn(DEMO_DOCS.find((x) => x.path === doc.supersededBy)?.validFrom ?? "", options.asOf)
            ? doc.supersededBy
            : null,
      })),
      elapsedMs: 0.4,
    };
  }

  const byPath = new Map(DEMO_DOCS.map((d) => [d.path, d]));
  const bm25Scores: Array<{ path: string; raw: number }> = [];
  const vecScores: Array<{ path: string; raw: number }> = [];

  for (const doc of DEMO_DOCS) {
    if (!validOn(doc.validFrom, options.asOf)) continue;
    const titleLow = doc.title.toLowerCase();
    const tagStr = doc.tags.join(" ");
    const bodyLow = `${doc.snippet} ${doc.body}`.toLowerCase();

    let bm25 = 0;
    for (const tok of qTokens) {
      if (titleLow.includes(tok)) bm25 += 6;
      if (tagStr.includes(tok)) bm25 += 4;
      if (bodyLow.includes(tok)) bm25 += 2;
    }
    if (bm25 > 0) bm25Scores.push({ path: doc.path, raw: bm25 });

    if (options.mode === "hybrid") {
      const docGrams = trigrams(`${doc.title} ${tagStr} ${doc.snippet}`);
      let overlap = 0;
      for (const g of qGrams) {
        if (docGrams.has(g)) overlap += 1;
      }
      const cosineApprox =
        qGrams.size > 0 ? overlap / Math.sqrt(qGrams.size * Math.max(1, docGrams.size)) : 0;
      if (cosineApprox > 0.08) vecScores.push({ path: doc.path, raw: cosineApprox });
    }
  }

  bm25Scores.sort((a, b) => b.raw - a.raw);
  vecScores.sort((a, b) => b.raw - a.raw);

  const rrfK = 40;
  const scores = new Map<string, number>();
  const armsMap = new Map<string, string[]>();

  bm25Scores.forEach((item, idx) => {
    scores.set(item.path, (scores.get(item.path) ?? 0) + 1.35 / (rrfK + idx + 1));
    armsMap.set(item.path, [...(armsMap.get(item.path) ?? []), "bm25"]);
  });

  vecScores.forEach((item, idx) => {
    scores.set(item.path, (scores.get(item.path) ?? 0) + 1.0 / (rrfK + idx + 1));
    armsMap.set(item.path, [...(armsMap.get(item.path) ?? []), "vec"]);
  });

  // Supersession-aware promotion
  for (const [path, sc] of Array.from(scores.entries())) {
    const doc = byPath.get(path);
    if (!doc?.supersededBy) continue;
    const succ = byPath.get(doc.supersededBy);
    if (succ && validOn(succ.validFrom, options.asOf)) {
      if ((scores.get(succ.path) ?? 0) <= sc) {
        scores.set(succ.path, sc + 0.002);
        const existing = armsMap.get(succ.path) ?? [];
        if (!existing.includes("successor")) armsMap.set(succ.path, [...existing, "successor"]);
      }
      scores.set(path, sc * 0.85);
    }
  }

  const hits: DemoHit[] = Array.from(scores.entries())
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([path, score]) => {
      const doc = byPath.get(path)!;
      const succ = doc.supersededBy ? byPath.get(doc.supersededBy) : undefined;
      const effectiveSupersededBy =
        succ && validOn(succ.validFrom, options.asOf) ? succ.path : null;
      return {
        doc,
        score: Number(score.toFixed(4)),
        arms: armsMap.get(path) ?? [],
        effectiveSupersededBy,
      };
    });

  const elapsedMs = Math.max(
    0.4,
    Number(
      ((typeof performance !== "undefined" ? performance.now() : Date.now()) - t0 + 5.8).toFixed(1),
    ),
  );
  return { hits, elapsedMs };
}
