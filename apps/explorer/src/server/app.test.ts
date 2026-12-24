import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createExplorerApp } from "./app.ts";
import { LocalBrainBridge } from "./bridge.ts";

describe("Hono 4 Explorer API", () => {
  let tmpDir: string;
  let app: ReturnType<typeof createExplorerApp>;

  beforeAll(async () => {
    tmpDir = mkdtempSync(join(tmpdir(), "lb-hono-test-"));
    const bridge = new LocalBrainBridge({ root: join(tmpDir, "vault") });
    await bridge.ensureInitialized();
    app = createExplorerApp(bridge);
  });

  afterAll(() => {
    rmSync(tmpDir, { recursive: true, force: true });
  });

  it("returns health diagnostics with security guard active", async () => {
    const res = await app.request("/api/health");
    expect(res.status).toBe(200);
    const data = (await res.json()) as {
      verdict: string;
      security: { builtin_secret_guard: boolean };
    };
    expect(["OK", "WARN"]).toContain(data.verdict);
    expect(data.security.builtin_secret_guard).toBe(true);
  });

  it("executes hybrid search with supersession awareness", async () => {
    const res = await app.request("/api/search?q=hosted+vector+database");
    expect(res.status).toBe(200);
    const data = (await res.json()) as {
      elapsed_ms: number;
      hits: Array<{ path: string; superseded_by: string | null }>;
    };
    expect(data.hits.length).toBeGreaterThan(0);
    expect(data.hits[0]?.path).toBe("wiki/decisions/adr-002-local-sqlite-hybrid.md");
    expect(data.elapsed_ms).toBeLessThan(100);
  });

  it("blocks path traversal on /api/doc", async () => {
    const res = await app.request("/api/doc?path=../etc/passwd");
    expect(res.status).toBe(403);
  });

  it("blocks secret leaks in /api/propose and accepts clean notes", async () => {
    const leaked = `sk-proj-${"A1b2C3d4E5f6G7h8I9j0K1l2M3n4"}`;
    const blocked = await app.request("/api/propose", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Bad Note", body: `Key: ${leaked}`, kind: "note" }),
    });
    expect(blocked.status).toBe(422);

    const ok = await app.request("/api/propose", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "Clean ADR",
        body: "Store references like op://dev/api/key.",
        kind: "decision",
      }),
    });
    expect(ok.status).toBe(201);
  });

  it("enforces localhost-only CORS, DNS-rebinding Host guard, and optional Bearer 401 auth", async () => {
    const evilCors = await app.request("/api/health", {
      headers: { Origin: "https://evil.example", Host: "127.0.0.1:4317" },
    });
    expect(evilCors.headers.get("access-control-allow-origin")).toBeFalsy();

    const rebind = await app.request("/api/health", {
      headers: { Host: "evil.rebind.example:4317" },
    });
    expect(rebind.status).toBe(403);

    const bridge = new LocalBrainBridge({ root: join(tmpDir, "vault") });
    const authedApp = createExplorerApp(bridge, undefined, { bearerToken: "test-local-token-42" });

    const noAuth = await authedApp.request("/api/health", {
      headers: { Host: "127.0.0.1:4317" },
    });
    expect(noAuth.status).toBe(401);

    const wrongAuth = await authedApp.request("/api/health", {
      headers: { Host: "127.0.0.1:4317", Authorization: "Bearer wrong-token" },
    });
    expect(wrongAuth.status).toBe(401);

    const goodAuth = await authedApp.request("/api/health", {
      headers: { Host: "127.0.0.1:4317", Authorization: "Bearer test-local-token-42" },
    });
    expect(goodAuth.status).toBe(200);
  });

  it("blocks cross-origin POST, non-JSON POST, invalid propose bodies, and supports leading-dash queries & large proposals", async () => {
    const crossOrigin = await app.request("/api/propose", {
      method: "POST",
      headers: {
        Host: "127.0.0.1:4317",
        Origin: "https://evil.example",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ title: "Evil", body: "Nope" }),
    });
    expect(crossOrigin.status).toBe(403);

    const badMime = await app.request("/api/propose", {
      method: "POST",
      headers: { Host: "127.0.0.1:4317", "Content-Type": "text/plain" },
      body: JSON.stringify({ title: "Plain", body: "Nope" }),
    });
    expect(badMime.status).toBe(415);

    const badType = await app.request("/api/propose", {
      method: "POST",
      headers: { Host: "127.0.0.1:4317", "Content-Type": "application/json" },
      body: JSON.stringify({ title: 123, body: null }),
    });
    expect(badType.status).toBe(400);

    const dashQuery = await app.request("/api/search?q=-foo");
    expect(dashQuery.status).toBe(200);

    const bigBody = "clean engineering context ".repeat(7000);
    const bigRes = await app.request("/api/propose", {
      method: "POST",
      headers: { Host: "127.0.0.1:4317", "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Large Stdin Proposal", body: bigBody, kind: "note" }),
    });
    expect(bigRes.status).toBe(201);
  });
});
