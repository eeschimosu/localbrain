import { runDemoSearch } from "../data/demoCorpus.ts";
import { citationLine } from "../data/vaultNotes.ts";
import {
  buildDemoGraph,
  buildMcpManifest,
  DATA_BOUNDARY_NOTE,
  findDemoNote,
  handleDemoMcp,
  MAX_DEMO_QUERY_CHARS,
} from "./mcp.ts";
import { handlePro, type ProEnv, type WaitlistDb } from "../suite-pro/pro-worker.ts";
import { BASE_URL, buildOpenApiSpec } from "./openapi.ts";

const MAX_WORKER_BODY_BYTES = 64 * 1024; // 64 KiB

export interface WorkerEnv extends ProEnv {
  SITE_URL?: string;
  DB?: WaitlistDb;
  ASSETS?: {
    fetch(request: Request): Promise<Response>;
  };
}

const SECURITY_HEADERS: Record<string, string> = {
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
};

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id",
};

const RATE_LIMIT_MAX = 60;
const RATE_LIMIT_WINDOW_MS = 60_000;

interface RateBucket {
  count: number;
  resetAt: number;
}

const rateBuckets = new Map<string, RateBucket>();

export function resetRateLimiter(): void {
  rateBuckets.clear();
}

function checkRateLimit(
  clientKey: string,
  now = Date.now(),
  limit = RATE_LIMIT_MAX,
): { allowed: boolean; remaining: number; retryAfter: number } {
  // Periodic eviction to bound memory in long-lived isolates
  if (rateBuckets.size > 2000) {
    for (const [k, v] of rateBuckets.entries()) {
      if (v.resetAt <= now) rateBuckets.delete(k);
    }
  }
  const existing = rateBuckets.get(clientKey);
  if (!existing || existing.resetAt <= now) {
    rateBuckets.set(clientKey, { count: 1, resetAt: now + RATE_LIMIT_WINDOW_MS });
    return { allowed: true, remaining: limit - 1, retryAfter: 0 };
  }
  if (existing.count >= limit) {
    return {
      allowed: false,
      remaining: 0,
      retryAfter: Math.max(1, Math.ceil((existing.resetAt - now) / 1000)),
    };
  }
  existing.count += 1;
  return { allowed: true, remaining: limit - existing.count, retryAfter: 0 };
}

function jsonResponse(
  data: unknown,
  status = 200,
  extraHeaders: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      ...SECURITY_HEADERS,
      ...CORS_HEADERS,
      ...extraHeaders,
    },
  });
}

function textResponse(body: string, contentType: string, status = 200): Response {
  return new Response(body, {
    status,
    headers: {
      "Content-Type": contentType,
      ...SECURITY_HEADERS,
      "Cache-Control": "public, max-age=3600",
    },
  });
}

function buildRobotsTxt(baseUrl: string): string {
  return `User-agent: *
Allow: /

Sitemap: ${baseUrl}/sitemap.xml
# LLM & AI agent discovery: ${baseUrl}/llms.txt
`;
}

function buildSitemapXml(baseUrl: string): string {
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>${baseUrl}/</loc>
    <lastmod>2026-12-22</lastmod>
    <changefreq>weekly</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>${baseUrl}/privacy</loc>
    <lastmod>2026-12-22</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>
  <url>
    <loc>${baseUrl}/terms</loc>
    <lastmod>2026-12-24</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>
</urlset>
`;
}

function buildLlmsTxt(baseUrl: string): string {
  return `# LocalBrain

> Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP). Plain Markdown in git is the sole source of truth, shared across Claude Code, Cursor, Codex, Antigravity, Gemini CLI, Windsurf, and T3 Code in 23 ms p50 across 1,000 notes (4.3 ms across 100 notes) with mandatory gitleaks secret scanning and zero cloud lock-in.

## Quick Start (Local CLI)

- Install and initialize a local vault: \`uv tool install "git+https://github.com/eeschimosu/localbrain#subdirectory=packages/engine" && localbrain init ~/brain\` (or \`nix profile install github:eeschimosu/localbrain && localbrain init ~/brain\`)
- Hybrid search (supersession-aware): \`localbrain --root ~/brain search "hosted vector database"\`
- Time-travel supersession query: \`localbrain --root ~/brain search "hosted vector database" --as-of 2026-09-01\`
- Connect supported coding harnesses: \`localbrain --root ~/brain connect --harness all --apply\`
- Run the local MCP server (stdio): \`localbrain-mcp --root ~/brain\`
- Conflict-free multi-machine git sync: \`localbrain --root ~/brain sync push\` (\`merge=lines\` 3-way merge driver + pre-push \`gitleaks\` guard)

## Live Web Agent & API Surface

- Homepage & Interactive Playground: ${baseUrl}/
- Privacy Policy: ${baseUrl}/privacy
- Terms of Use: ${baseUrl}/terms
- Live Read-Only Demo Streamable HTTP MCP Endpoint: \`POST ${baseUrl}/mcp\`
- MCP Discovery Manifest: ${baseUrl}/.well-known/mcp.json
- OpenAPI 3.1 Specification: ${baseUrl}/openapi.json (alias: ${baseUrl}/api/openapi.json)
- Demo REST API:
  - \`GET ${baseUrl}/api/demo/search?q=hosted+vector+database&mode=hybrid&as_of=2026-09-01\`
  - \`GET ${baseUrl}/api/demo/note?path=wiki/decisions/adr-002-local-sqlite-hybrid.md\`
  - \`GET ${baseUrl}/api/demo/graph\`

## Live Demo MCP Tools (\`POST /mcp\`)

- \`search\`: Hybrid BM25 + semantic search with supersession promotion (\`query\`, optional \`mode\`: \`hybrid\`|\`bm25\`, optional \`as_of\`: \`YYYY-MM-DD\`).
- \`get\`: Read a single synthetic engineering note from the public demo vault by relative \`path\`.
- \`graph\`: Return all demo vault nodes and \`[[wikilink]]\` / \`supersedes\` edges.

## Browser WebMCP Tools

When visited in a WebMCP-enabled browser (\`navigator.modelContext.registerTool\`), the homepage registers:
- \`search_demo_vault\`: Search the interactive playground and update results live.
- \`get_demo_note\`: Select and inspect a specific note in the playground.
- \`inspect_knowledge_graph\`: Switch to the knowledge graph view and return structured nodes and edges.
`;
}

/** Static assets answer Range requests with a full 200, and Safari will not play video without a 206. */
async function serveMedia(
  request: Request,
  assets: NonNullable<WorkerEnv["ASSETS"]>,
): Promise<Response> {
  const upstreamHeaders = new Headers(request.headers);
  upstreamHeaders.delete("Range");
  upstreamHeaders.delete("If-Range");
  const res = await assets.fetch(
    new Request(request.url, { method: request.method, headers: upstreamHeaders }),
  );
  if (res.status !== 200) return res;

  const headers = new Headers(res.headers);
  headers.set("Accept-Ranges", "bytes");
  const [, from = "", to = ""] =
    /^bytes=(\d*)-(\d*)$/.exec(request.headers.get("Range")?.trim() ?? "") ?? [];
  const ifRange = request.headers.get("If-Range");
  const ignored =
    request.method !== "GET" ||
    (!from && !to) ||
    (from !== "" && to !== "" && Number(to) < Number(from)) ||
    (ifRange !== null && ifRange !== res.headers.get("ETag"));
  if (ignored) return new Response(res.body, { status: 200, headers });

  const body = await res.arrayBuffer();
  const size = body.byteLength;
  // "bytes=-500" asks for the last 500 bytes
  const start = from ? Number(from) : Math.max(0, size - Number(to));
  const end = from && to ? Math.min(Number(to), size - 1) : size - 1;
  if (start >= size) {
    headers.set("Content-Range", `bytes */${size}`);
    headers.delete("Content-Length");
    return new Response(null, { status: 416, headers });
  }
  headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
  headers.set("Content-Length", String(end - start + 1));
  return new Response(body.slice(start, end + 1), { status: 206, headers });
}

/** Where to send a plain-http visitor. Only the edge sets cf-ray, so `wrangler dev` stays on http. */
function httpsUpgrade(request: Request): Response | null {
  if (!request.url.startsWith("http:") || !request.headers.has("cf-ray")) return null;
  return new Response(null, {
    status: request.method === "GET" || request.method === "HEAD" ? 301 : 308,
    headers: { Location: request.url.replace("http:", "https:") },
  });
}

export async function handleWorkerRequest(
  request: Request,
  env: WorkerEnv,
  rateLimitMax = RATE_LIMIT_MAX,
): Promise<Response> {
  const upgrade = httpsUpgrade(request);
  if (upgrade) return upgrade;

  const url = new URL(request.url);
  const path = url.pathname;
  const siteUrl = (env.SITE_URL ?? BASE_URL).replace(/\/+$/, "");

  if (url.hostname === "localbrain.anvilwolf.com") {
    const target = `${siteUrl}${path}${url.search}`;
    const status = request.method === "GET" || request.method === "HEAD" ? 301 : 308;
    return new Response(null, {
      status,
      headers: {
        Location: target,
        ...SECURITY_HEADERS,
        "Cache-Control": "public, max-age=3600",
      },
    });
  }

  if (
    request.method === "OPTIONS" &&
    (path === "/mcp" ||
      path.startsWith("/api/") ||
      path === "/openapi.json" ||
      path === "/.well-known/mcp.json")
  ) {
    return new Response(null, { status: 204, headers: { ...SECURITY_HEADERS, ...CORS_HEADERS } });
  }

  const isRead = request.method === "GET" || request.method === "HEAD";

  // SEO & AEO machine-readable endpoints with exact Content-Type (GET + HEAD)
  if (isRead && path === "/robots.txt") {
    return textResponse(
      request.method === "HEAD" ? "" : buildRobotsTxt(siteUrl),
      "text/plain; charset=utf-8",
    );
  }
  if (isRead && path === "/sitemap.xml") {
    return textResponse(
      request.method === "HEAD" ? "" : buildSitemapXml(siteUrl),
      "application/xml; charset=utf-8",
    );
  }
  if (isRead && path === "/llms.txt") {
    return textResponse(
      request.method === "HEAD" ? "" : buildLlmsTxt(siteUrl),
      "text/markdown; charset=utf-8",
    );
  }

  // OpenAPI 3.1 + MCP discovery manifest (GET + HEAD)
  if (isRead && (path === "/openapi.json" || path === "/api/openapi.json")) {
    const res = jsonResponse(buildOpenApiSpec(siteUrl), 200, {
      "Cache-Control": "public, max-age=3600",
    });
    return request.method === "HEAD"
      ? new Response(null, { status: 200, headers: res.headers })
      : res;
  }
  if (isRead && path === "/.well-known/mcp.json") {
    const res = jsonResponse(buildMcpManifest(siteUrl), 200, {
      "Cache-Control": "public, max-age=3600",
    });
    return request.method === "HEAD"
      ? new Response(null, { status: 200, headers: res.headers })
      : res;
  }

  if (isRead && path === "/api/health") {
    const res = jsonResponse({ ok: true, service: "localbrain" }, 200, {
      "Cache-Control": "no-store",
    });
    return request.method === "HEAD"
      ? new Response(null, { status: 200, headers: res.headers })
      : res;
  }

  // Rate-limited live demo MCP and REST endpoints
  if (path === "/mcp" || path.startsWith("/api/demo/")) {
    const clientIp =
      request.headers.get("CF-Connecting-IP") ??
      request.headers.get("X-Forwarded-For")?.split(",")[0]?.trim() ??
      "anonymous";
    const rl = checkRateLimit(clientIp, Date.now(), rateLimitMax);
    const rlHeaders: Record<string, string> = {
      "X-RateLimit-Limit": String(rateLimitMax),
      "X-RateLimit-Remaining": String(rl.remaining),
    };
    if (!rl.allowed) {
      return jsonResponse(
        {
          error:
            "Rate limit exceeded on public demo endpoint. Run LocalBrain locally for unlimited speed.",
          retry_after: rl.retryAfter,
        },
        429,
        { ...rlHeaders, "Retry-After": String(rl.retryAfter) },
      );
    }

    if (path === "/mcp") {
      if (request.method !== "POST") {
        return jsonResponse(
          {
            error: "Use POST /mcp with a JSON-RPC 2.0 MCP payload.",
            manifest: `${siteUrl}/.well-known/mcp.json`,
            openapi: `${siteUrl}/openapi.json`,
          },
          405,
          { ...rlHeaders, Allow: "POST, OPTIONS" },
        );
      }
      const contentLen = request.headers.get("Content-Length");
      if (contentLen && Number(contentLen) > MAX_WORKER_BODY_BYTES) {
        return jsonResponse(
          {
            jsonrpc: "2.0",
            id: null,
            error: {
              code: -32600,
              message: `Payload too large (max ${MAX_WORKER_BODY_BYTES} bytes)`,
            },
          },
          413,
          rlHeaders,
        );
      }
      const rawText = await request.text();
      if (new TextEncoder().encode(rawText).byteLength > MAX_WORKER_BODY_BYTES) {
        return jsonResponse(
          {
            jsonrpc: "2.0",
            id: null,
            error: {
              code: -32600,
              message: `Payload too large (max ${MAX_WORKER_BODY_BYTES} bytes)`,
            },
          },
          413,
          rlHeaders,
        );
      }
      let payload: unknown;
      try {
        payload = JSON.parse(rawText);
      } catch {
        return jsonResponse(
          {
            jsonrpc: "2.0",
            id: null,
            error: { code: -32700, message: "Parse error: invalid JSON" },
          },
          400,
          rlHeaders,
        );
      }
      const resp = handleDemoMcp(payload);
      if (resp === null) {
        return new Response(null, {
          status: 202,
          headers: { ...SECURITY_HEADERS, ...CORS_HEADERS, ...rlHeaders },
        });
      }
      return jsonResponse(resp, 200, rlHeaders);
    }

    if (request.method === "GET" && path === "/api/demo/search") {
      const q = (url.searchParams.get("q") ?? "hosted vector database").trim();
      if (q.length > MAX_DEMO_QUERY_CHARS) {
        return jsonResponse(
          { error: `Query exceeds maximum length (${MAX_DEMO_QUERY_CHARS} characters)` },
          400,
          rlHeaders,
        );
      }
      const mode = url.searchParams.get("mode") === "bm25" ? "bm25" : "hybrid";
      const asOfParam = url.searchParams.get("as_of") ?? "";
      const asOf = /^\d{4}-\d{2}-\d{2}$/.test(asOfParam) ? asOfParam : undefined;
      const res = runDemoSearch(q, { mode, asOf });
      return jsonResponse(
        {
          query: q,
          mode,
          as_of: asOf ?? null,
          elapsed_ms: res.elapsedMs,
          note: DATA_BOUNDARY_NOTE,
          hits: res.hits.map((h) => ({
            path: h.doc.path,
            line: citationLine(h.doc.path, q),
            title: h.doc.title,
            scope: h.doc.scope,
            updated: h.doc.updated,
            score: h.score,
            arms: h.arms,
            superseded_by: h.effectiveSupersededBy,
            snippet: h.doc.snippet,
          })),
        },
        200,
        rlHeaders,
      );
    }

    if (request.method === "GET" && path === "/api/demo/note") {
      const notePath = url.searchParams.get("path") ?? "";
      if (!notePath.trim()) {
        return jsonResponse({ error: "Missing required query parameter: path" }, 400, rlHeaders);
      }
      const found = findDemoNote(notePath);
      if ("error" in found) {
        return jsonResponse({ error: found.error }, found.status, rlHeaders);
      }
      return jsonResponse({ ...found.doc, note: DATA_BOUNDARY_NOTE }, 200, rlHeaders);
    }

    if (request.method === "GET" && path === "/api/demo/graph") {
      return jsonResponse({ ...buildDemoGraph(), note: DATA_BOUNDARY_NOTE }, 200, rlHeaders);
    }
  }

  if (path === "/api/pro" || path.startsWith("/api/pro/")) {
    const clientIp = request.headers.get("CF-Connecting-IP") ?? "anonymous";
    if (!checkRateLimit(`pro:${clientIp}`).allowed) {
      return jsonResponse({ message: "Too many requests. Try again in a minute." }, 429);
    }
    const res = await handlePro(request, env ?? {}, "localbrain", siteUrl);
    if (res) return res;
  }

  if (path === "/api" || path.startsWith("/api/")) {
    const res = jsonResponse({ error: "Not found" }, 404);
    return request.method === "HEAD"
      ? new Response(null, { status: 404, headers: res.headers })
      : res;
  }

  if (env.ASSETS) {
    if (isRead && path.startsWith("/samples/") && path.endsWith(".mp4")) {
      return serveMedia(request, env.ASSETS);
    }
    return env.ASSETS.fetch(request);
  }
  return new Response("Not found", { status: 404, headers: SECURITY_HEADERS });
}

export default {
  fetch(request: Request, env: WorkerEnv): Promise<Response> {
    return handleWorkerRequest(request, env);
  },
};
