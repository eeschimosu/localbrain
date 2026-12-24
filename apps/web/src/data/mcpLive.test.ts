import { describe, expect, it } from "vitest";
import { buildSearchCall, runLiveCall } from "./mcpLive.ts";

describe("mcpLive (live POST /mcp tester)", () => {
  it("builds JSON-RPC search call with mode bm25 (never no_vectors)", () => {
    const raw = buildSearchCall("sqlite hybrid", "bm25", "2026-09-01");
    const parsed = JSON.parse(raw) as {
      method: string;
      params: { name: string; arguments: Record<string, unknown> };
    };
    expect(parsed.method).toBe("tools/call");
    expect(parsed.params.name).toBe("search");
    expect(parsed.params.arguments).toEqual({
      query: "sqlite hybrid",
      mode: "bm25",
      as_of: "2026-09-01",
    });
    expect("no_vectors" in parsed.params.arguments).toBe(false);
  });

  it("extracts only validated vault citations on HTTP 200", async () => {
    const body = buildSearchCall("hosted vector database", "hybrid", "");
    const payload = {
      jsonrpc: "2.0",
      id: 1,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify({
              hits: [
                { path: "wiki/decisions/adr-002-local-sqlite-hybrid.md", line: 14 },
                { path: "wiki/nonexistent-injected.md", line: 1 },
              ],
            }),
          },
        ],
        isError: false,
      },
    };
    const res = await runLiveCall(
      body,
      async () =>
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    );
    expect(res.kind).toBe("live");
    if (res.kind === "live") {
      expect(res.status).toBe(200);
      expect(res.error).toBeUndefined();
      expect(res.citations).toEqual([
        { path: "wiki/decisions/adr-002-local-sqlite-hybrid.md", line: 14 },
      ]);
    }
  });

  it("handles 429 rate limits using retry_after", async () => {
    const res = await runLiveCall(
      buildSearchCall("sqlite", "hybrid", ""),
      async () =>
        new Response(JSON.stringify({ error: "Rate limit exceeded", retry_after: 12 }), {
          status: 429,
          headers: { "Content-Type": "application/json", "Retry-After": "12" },
        }),
    );
    expect(res.kind).toBe("live");
    if (res.kind === "live") {
      expect(res.status).toBe(429);
      expect(res.error).toBe("HTTP 429 · try again in 12 s");
    }
  });

  it("falls back to no-worker on 501 HTML, non-JSON-RPC 200, or network error", async () => {
    const body = buildSearchCall("sqlite", "hybrid", "");

    const html501 = await runLiveCall(
      body,
      async () => new Response("<html>501 Unsupported</html>", { status: 501 }),
    );
    expect(html501).toEqual({ kind: "no-worker", status: 501, body });

    const nonRpc200 = await runLiveCall(
      body,
      async () => new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );
    expect(nonRpc200).toEqual({ kind: "no-worker", status: 200, body });

    const netErr = await runLiveCall(body, async () => {
      throw new TypeError("Failed to fetch");
    });
    expect(netErr).toEqual({ kind: "no-worker", status: null, body });
  });

  it("surfaces JSON-RPC protocol errors cleanly", async () => {
    const res = await runLiveCall(
      buildSearchCall("sqlite", "hybrid", ""),
      async () =>
        new Response(
          JSON.stringify({
            jsonrpc: "2.0",
            id: 1,
            error: { code: -32602, message: "Invalid params" },
          }),
          { status: 200 },
        ),
    );
    expect(res.kind).toBe("live");
    if (res.kind === "live") {
      expect(res.error).toContain("Invalid params");
      expect(res.citations).toEqual([]);
    }
  });
});
