import { timingSafeEqual } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { extname, resolve } from "node:path";
import { Hono } from "hono";
import { cors } from "hono/cors";
import { LocalBrainBridge } from "./bridge.ts";

const MIME: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
};

const LOCAL_ORIGIN_RE = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/i;
const LOCAL_HOST_RE = /^(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/i;

export interface ExplorerAppOptions {
  bearerToken?: string;
}

function safeTokenMatch(actual: string, expected: string): boolean {
  const a = Buffer.from(actual);
  const b = Buffer.from(expected);
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

export function createExplorerApp(
  bridge: LocalBrainBridge,
  staticDir?: string,
  options?: ExplorerAppOptions,
): Hono {
  const app = new Hono();
  const bearerToken = options?.bearerToken ?? process.env.LOCALBRAIN_EXPLORER_TOKEN ?? "";

  // Restrict CORS strictly to localhost origins (prevents cross-site reads from random browser tabs)
  app.use(
    "/api/*",
    cors({
      origin: (origin) => (origin && LOCAL_ORIGIN_RE.test(origin) ? origin : ""),
      allowMethods: ["GET", "POST", "OPTIONS"],
      allowHeaders: ["Content-Type", "Authorization"],
    }),
  );

  // DNS-rebinding Host guard + optional Bearer token auth for local/tunneled access
  app.use("/api/*", async (c, next) => {
    const host = c.req.header("host");
    if (host && !LOCAL_HOST_RE.test(host.trim())) {
      return c.json({ error: "Forbidden host header (DNS rebinding guard)" }, 403);
    }
    if (bearerToken) {
      const auth = c.req.header("authorization") ?? "";
      if (!safeTokenMatch(auth, `Bearer ${bearerToken}`)) {
        return c.json({ error: "Unauthorized" }, 401);
      }
    }
    await next();
  });

  app.get("/api/health", async (c) => {
    await bridge.ensureInitialized();
    const data = await bridge.run(["health"]);
    return c.json(data);
  });

  app.get("/api/search", async (c) => {
    await bridge.ensureInitialized();
    const q = (c.req.query("q") ?? "").trim();
    const scope = (c.req.query("scope") ?? "").trim();
    const asOf = (c.req.query("as_of") ?? "").trim();
    const noVectors = c.req.query("no_vectors") === "1";
    const k = Math.min(25, Math.max(1, Number(c.req.query("k") ?? "12") || 12));

    if (!q) {
      const graph = await bridge.run<{ nodes: Array<Record<string, unknown>> }>(["index", "graph"]);
      return c.json({ query: "", elapsed_ms: 0, hits: [], all_docs: graph.nodes });
    }

    const args = ["search", q, "--k", String(k)];
    if (scope && scope !== "all") args.push("--scope", scope);
    if (asOf) args.push("--as-of", asOf);
    if (noVectors) args.push("--no-vectors");

    const data = await bridge.run(args);
    return c.json(data);
  });

  app.get("/api/graph", async (c) => {
    await bridge.ensureInitialized();
    const data = await bridge.run(["index", "graph"]);
    return c.json(data);
  });

  app.get("/api/doc", async (c) => {
    await bridge.ensureInitialized();
    const path = (c.req.query("path") ?? "").trim();
    if (!path) {
      return c.json({ error: "Missing path parameter" }, 400);
    }
    try {
      const [doc, links] = await Promise.all([
        bridge.run(["get", path]),
        bridge.run(["links", path]),
      ]);
      return c.json({ doc, links });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unable to read document";
      const status =
        message.toLowerCase().includes("forbidden") || message.toLowerCase().includes("escapes")
          ? 403
          : 404;
      return c.json({ error: message }, status);
    }
  });

  app.get("/api/tasks", async (c) => {
    await bridge.ensureInitialized();
    const data = await bridge.run(["task", "list", "--status", "all"]);
    return c.json({ tasks: data });
  });

  app.get("/api/inbox", async (c) => {
    await bridge.ensureInitialized();
    try {
      const listing = await bridge.run<{ entries?: Array<{ name: string; path: string }> }>([
        "get",
        "inbox",
      ]);
      return c.json({ entries: listing.entries ?? [] });
    } catch {
      return c.json({ entries: [] });
    }
  });

  app.post("/api/propose", async (c) => {
    await bridge.ensureInitialized();
    const body = (await c.req.json()) as { title?: string; body?: string; kind?: string };
    const title = (body.title ?? "").trim();
    const content = (body.body ?? "").trim();
    const kind = (body.kind ?? "note").trim();
    if (!title || !content) {
      return c.json({ error: "Both title and body are required." }, 400);
    }
    try {
      const res = await bridge.run([
        "propose",
        "--title",
        title,
        "--body",
        content,
        "--kind",
        kind,
      ]);
      return c.json(res, 201);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Proposal rejected";
      return c.json({ error: message }, 422);
    }
  });

  app.get("/api/sync/status", async (c) => {
    await bridge.ensureInitialized();
    const data = await bridge.run(["sync", "status"]);
    return c.json(data);
  });

  app.get("/api/connect", async (c) => {
    await bridge.ensureInitialized();
    const data = await bridge.run(["connect", "--harness", "all"]);
    return c.json({ harnesses: data });
  });

  app.get("/api/eval", async (c) => {
    await bridge.ensureInitialized();
    try {
      const data = await bridge.run(["eval", "--k", "3"]);
      return c.json(data);
    } catch (err) {
      return c.json({ error: err instanceof Error ? err.message : "Eval unavailable" }, 404);
    }
  });

  if (staticDir && existsSync(staticDir)) {
    app.get("*", (c) => {
      const reqPath = c.req.path === "/" ? "/index.html" : c.req.path;
      const safeRel = reqPath.replace(/^\/+/, "");
      let filePath = resolve(staticDir, safeRel);
      if (!filePath.startsWith(resolve(staticDir)) || !existsSync(filePath)) {
        filePath = resolve(staticDir, "index.html");
      }
      if (!existsSync(filePath)) {
        return c.text("Not found", 404);
      }
      const ext = extname(filePath);
      return c.body(readFileSync(filePath), 200, {
        "Content-Type": MIME[ext] ?? "application/octet-stream",
      });
    });
  }

  return app;
}
