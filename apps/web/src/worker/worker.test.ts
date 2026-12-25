import { beforeEach, describe, expect, it } from "vitest";
import { handleWorkerRequest, resetRateLimiter } from "./index.ts";

const emptyEnv = {};

describe("LocalBrain Cloudflare Worker (SEO/AEO + OpenAPI 3.1 + Live Demo MCP)", () => {
  beforeEach(() => {
    resetRateLimiter();
  });

  it("serves robots.txt, sitemap.xml, and llms.txt with exact content types", async () => {
    const robots = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/robots.txt"),
      emptyEnv,
    );
    expect(robots.status).toBe(200);
    expect(robots.headers.get("content-type")).toContain("text/plain");
    expect(await robots.text()).toContain("Sitemap: https://localbrain.iglustar.io/sitemap.xml");

    const sitemap = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/sitemap.xml"),
      emptyEnv,
    );
    expect(sitemap.status).toBe(200);
    expect(sitemap.headers.get("content-type")).toContain("application/xml");
    const sitemapBody = await sitemap.text();
    expect(sitemapBody).toContain("<loc>https://localbrain.iglustar.io/</loc>");
    expect(sitemapBody).toContain("<loc>https://localbrain.iglustar.io/privacy</loc>");
    expect(sitemapBody).toContain("<loc>https://localbrain.iglustar.io/terms</loc>");

    const llms = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/llms.txt"),
      emptyEnv,
    );
    expect(llms.status).toBe(200);
    expect(llms.headers.get("content-type")).toContain("text/markdown");
    const llmsBody = await llms.text();
    expect(llmsBody).toContain("POST https://localbrain.iglustar.io/mcp");
    expect(llmsBody).toContain("https://localbrain.iglustar.io/openapi.json");

    const headLlms = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/llms.txt", { method: "HEAD" }),
      emptyEnv,
    );
    expect(headLlms.status).toBe(200);
    expect(headLlms.headers.get("content-type")).toContain("text/markdown");

    const headOpenApi = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/openapi.json", { method: "HEAD" }),
      emptyEnv,
    );
    expect(headOpenApi.status).toBe(200);
    expect(headOpenApi.headers.get("content-type")).toContain("application/json");
  });

  it("serves OpenAPI 3.1 at /openapi.json and /api/openapi.json plus /.well-known/mcp.json", async () => {
    for (const path of ["/openapi.json", "/api/openapi.json"]) {
      const res = await handleWorkerRequest(
        new Request(`https://localbrain.iglustar.io${path}`),
        emptyEnv,
      );
      expect(res.status).toBe(200);
      const spec = (await res.json()) as { openapi: string; paths: Record<string, unknown> };
      expect(spec.openapi).toBe("3.1.0");
      expect(spec.paths["/mcp"]).toBeDefined();
      expect(spec.paths["/api/demo/search"]).toBeDefined();
    }

    const manifest = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/.well-known/mcp.json"),
      emptyEnv,
    );
    expect(manifest.status).toBe(200);
    const data = (await manifest.json()) as {
      readonly: boolean;
      tools: string[];
      transport: { endpoint: string };
    };
    expect(data.readonly).toBe(true);
    expect(data.tools).toEqual(["search", "get", "graph"]);
    expect(data.transport.endpoint).toBe("https://localbrain.iglustar.io/mcp");
  });

  it("handles Streamable HTTP MCP JSON-RPC lifecycle and read-only tools", async () => {
    const init = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "initialize", params: {} }),
      }),
      emptyEnv,
    );
    expect(init.status).toBe(200);
    const initJson = (await init.json()) as { result: { serverInfo: { name: string } } };
    expect(initJson.result.serverInfo.name).toBe("localbrain-demo");

    const search = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 2,
          method: "tools/call",
          params: {
            name: "search",
            arguments: { query: "hosted vector database", as_of: "2026-09-01" },
          },
        }),
      }),
      emptyEnv,
    );
    const searchJson = (await search.json()) as {
      result: { content: Array<{ text: string }>; isError: boolean };
    };
    expect(searchJson.result.isError).toBe(false);
    const payload = JSON.parse(searchJson.result.content[0]!.text) as {
      hits: Array<{ path: string; line: number | null }>;
    };
    expect(payload.hits[0]?.path).toBe("wiki/decisions/adr-001-cloud-vector-db.md");
    expect(typeof payload.hits[0]?.line).toBe("number");

    // Current-day hybrid search returns exact line 14 on ADR-002; bm25 returns no vec arm
    const liveHybrid = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 21,
          method: "tools/call",
          params: {
            name: "search",
            arguments: { query: "hosted vector database", mode: "hybrid" },
          },
        }),
      }),
      emptyEnv,
    );
    const liveHybridJson = (await liveHybrid.json()) as {
      result: { content: Array<{ text: string }> };
    };
    const hybridPayload = JSON.parse(liveHybridJson.result.content[0]!.text) as {
      hits: Array<{ path: string; line: number | null; arms: string[] }>;
    };
    expect(hybridPayload.hits[0]?.path).toBe("wiki/decisions/adr-002-local-sqlite-hybrid.md");
    expect(hybridPayload.hits[0]?.line).toBe(14);

    const liveBm25 = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 22,
          method: "tools/call",
          params: {
            name: "search",
            arguments: { query: "hosted vector database", mode: "bm25" },
          },
        }),
      }),
      emptyEnv,
    );
    const liveBm25Json = (await liveBm25.json()) as {
      result: { content: Array<{ text: string }> };
    };
    const bm25Payload = JSON.parse(liveBm25Json.result.content[0]!.text) as {
      hits: Array<{ path: string; arms: string[] }>;
    };
    expect(bm25Payload.hits.length).toBeGreaterThan(0);
    for (const h of bm25Payload.hits) {
      expect(h.arms).not.toContain("vec");
    }

    // Path traversal blocked on get
    const badGet = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 3,
          method: "tools/call",
          params: { name: "get", arguments: { path: "../etc/passwd" } },
        }),
      }),
      emptyEnv,
    );
    const badGetJson = (await badGet.json()) as { result: { isError: boolean } };
    expect(badGetJson.result.isError).toBe(true);
  });

  it("enforces per-IP rate limiting (429 Too Many Requests) on /mcp", async () => {
    const req = () =>
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json", "CF-Connecting-IP": "203.0.113.10" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "ping" }),
      });

    const r1 = await handleWorkerRequest(req(), emptyEnv, 2);
    const r2 = await handleWorkerRequest(req(), emptyEnv, 2);
    const r3 = await handleWorkerRequest(req(), emptyEnv, 2);
    expect(r1.status).toBe(200);
    expect(r2.status).toBe(200);
    expect(r3.status).toBe(429);
    expect(r3.headers.get("retry-after")).toBeTruthy();
  });

  it("returns JSON 404 for unknown /api/* paths", async () => {
    const res = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/api/__nonexistent__"),
      emptyEnv,
    );
    expect(res.status).toBe(404);
    expect(res.headers.get("content-type")).toContain("application/json");
    expect(await res.json()).toEqual({ error: "Not found" });
  });

  it("redirects legacy localbrain.anvilwolf.com requests to canonical localbrain.iglustar.io preserving path and query", async () => {
    const getRes = await handleWorkerRequest(
      new Request("https://localbrain.anvilwolf.com/api/demo/search?q=sqlite&mode=hybrid"),
      emptyEnv,
    );
    expect(getRes.status).toBe(301);
    expect(getRes.headers.get("location")).toBe(
      "https://localbrain.iglustar.io/api/demo/search?q=sqlite&mode=hybrid",
    );

    const rootRes = await handleWorkerRequest(
      new Request("https://localbrain.anvilwolf.com/"),
      emptyEnv,
    );
    expect(rootRes.status).toBe(301);
    expect(rootRes.headers.get("location")).toBe("https://localbrain.iglustar.io/");

    const postRes = await handleWorkerRequest(
      new Request("https://localbrain.anvilwolf.com/mcp", { method: "POST" }),
      emptyEnv,
    );
    expect(postRes.status).toBe(308);
    expect(postRes.headers.get("location")).toBe("https://localbrain.iglustar.io/mcp");
  });

  it("supports env-driven SITE_URL override for custom domain deployments", async () => {
    const env = { SITE_URL: "https://getlocalbrain.com" };
    const robots = await handleWorkerRequest(
      new Request("https://getlocalbrain.com/robots.txt"),
      env,
    );
    expect(await robots.text()).toContain("Sitemap: https://getlocalbrain.com/sitemap.xml");
    const manifest = await handleWorkerRequest(
      new Request("https://getlocalbrain.com/.well-known/mcp.json"),
      env,
    );
    const data = (await manifest.json()) as { transport: { endpoint: string } };
    expect(data.transport.endpoint).toBe("https://getlocalbrain.com/mcp");
  });

  it("validates JSON-RPC payloads, notifications, body size caps, and query limits", async () => {
    const nullBody = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "null",
      }),
      emptyEnv,
    );
    expect(nullBody.status).toBe(200);
    const nullJson = (await nullBody.json()) as { error: { code: number } };
    expect(nullJson.error.code).toBe(-32600);

    const notif = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/cancelled" }),
      }),
      emptyEnv,
    );
    expect(notif.status).toBe(202);

    const huge = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 9,
          method: "tools/call",
          params: { name: "search", arguments: { query: "a".repeat(70_000) } },
        }),
      }),
      emptyEnv,
    );
    expect(huge.status).toBe(413);

    const longRest = await handleWorkerRequest(
      new Request(`https://localbrain.iglustar.io/api/demo/search?q=${"a".repeat(1200)}`),
      emptyEnv,
    );
    expect(longRest.status).toBe(400);
  });

  it("answers byte-range requests for the demo video so Safari can play it", async () => {
    const seen: (string | null)[] = [];
    const env = {
      ASSETS: {
        fetch: async (req: Request) => {
          seen.push(req.headers.get("Range"));
          return new Response("0123456789", {
            headers: { "Content-Type": "video/mp4", ETag: '"v1"', "X-Frame-Options": "DENY" },
          });
        },
      },
    };
    const get = (headers: Record<string, string>, path = "/samples/demo.mp4") =>
      handleWorkerRequest(new Request(`https://localbrain.iglustar.io${path}`, { headers }), env);

    for (const [range, contentRange, body] of [
      ["bytes=0-1", "bytes 0-1/10", "01"],
      ["bytes=7-", "bytes 7-9/10", "789"],
      ["bytes=-3", "bytes 7-9/10", "789"],
      ["bytes=8-99", "bytes 8-9/10", "89"],
    ] as const) {
      const res = await get({ Range: range });
      expect(res.status, range).toBe(206);
      expect(res.headers.get("content-range")).toBe(contentRange);
      expect(res.headers.get("content-length")).toBe(String(body.length));
      expect(res.headers.get("content-type")).toBe("video/mp4");
      expect(res.headers.get("x-frame-options")).toBe("DENY");
      expect(await res.text()).toBe(body);
    }
    expect(seen).toEqual([null, null, null, null]);

    const past = await get({ Range: "bytes=10-" });
    expect(past.status).toBe(416);
    expect(past.headers.get("content-range")).toBe("bytes */10");

    const ignored: Record<string, string>[] = [
      {},
      { Range: "bytes=5-2" },
      { Range: "bytes=0-1,4-5" },
      { Range: "bytes=0-1", "If-Range": '"old"' },
    ];
    for (const headers of ignored) {
      const res = await get(headers);
      expect(res.status).toBe(200);
      expect(res.headers.get("accept-ranges")).toBe("bytes");
      expect(await res.text()).toBe("0123456789");
    }
    expect((await get({ Range: "bytes=0-1" }, "/samples/demo-poster.webp")).status).toBe(200);
  });

  it("answers /api/pro and keeps the sale closed without its secrets", async () => {
    const get = (path: string) =>
      handleWorkerRequest(new Request(`https://localbrain.iglustar.io${path}`), emptyEnv);
    expect(await (await get("/api/pro")).json()).toMatchObject({ sale: "closed", app: 29 });
    expect((await get("/api/pro/checkout")).status).toBe(405);
    expect((await get("/api/pro/x")).status).toBe(404);
  });

  it("answers GET and HEAD /api/health with 200 JSON", async () => {
    const res = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/api/health"),
      emptyEnv,
    );
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(await res.json()).toEqual({ ok: true, service: "localbrain" });

    const head = await handleWorkerRequest(
      new Request("https://localbrain.iglustar.io/api/health", { method: "HEAD" }),
      emptyEnv,
    );
    expect(head.status).toBe(200);
  });
});
