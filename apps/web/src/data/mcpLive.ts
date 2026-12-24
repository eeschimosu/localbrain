import { VAULT_NOTES } from "./vaultNotes.ts";

export interface LiveCitation {
  path: string;
  line: number | null;
}

export type LiveResult =
  | {
      kind: "live";
      status: number;
      ms: number;
      body: string;
      raw: string;
      citations: LiveCitation[];
      error?: string;
    }
  | {
      kind: "no-worker";
      status: number | null;
      body: string;
    };

export function buildSearchCall(query: string, mode: "hybrid" | "bm25", asOf: string): string {
  const args: Record<string, unknown> = {
    query: query.trim(),
    mode,
  };
  if (asOf) args.as_of = asOf;
  return JSON.stringify(
    {
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name: "search",
        arguments: args,
      },
    },
    null,
    2,
  );
}

function extractCitations(rpcObj: Record<string, unknown>): LiveCitation[] {
  const result = rpcObj.result;
  if (!result || typeof result !== "object") return [];
  const content = (result as { content?: unknown }).content;
  if (!Array.isArray(content) || content.length === 0) return [];
  const firstText = (content[0] as { text?: unknown })?.text;
  if (typeof firstText !== "string") return [];
  try {
    const inner = JSON.parse(firstText) as { hits?: unknown };
    if (!Array.isArray(inner.hits)) return [];
    const out: LiveCitation[] = [];
    for (const h of inner.hits) {
      if (!h || typeof h !== "object") continue;
      const path = (h as { path?: unknown }).path;
      const line = (h as { line?: unknown }).line;
      if (typeof path === "string" && Object.prototype.hasOwnProperty.call(VAULT_NOTES, path)) {
        out.push({
          path,
          line: typeof line === "number" && Number.isInteger(line) && line > 0 ? line : null,
        });
      }
    }
    return out;
  } catch {
    return [];
  }
}

export async function runLiveCall(
  body: string,
  fetchImpl: typeof fetch = fetch,
): Promise<LiveResult> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 8000);
  const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
  try {
    const res = await fetchImpl("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      signal: controller.signal,
    });
    const raw = await res.text();
    const ms = Math.max(
      1,
      Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - t0),
    );

    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      return { kind: "no-worker", status: res.status, body };
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { kind: "no-worker", status: res.status, body };
    }
    const obj = parsed as Record<string, unknown>;

    if (res.status === 429) {
      const retryAfter =
        typeof obj.retry_after === "number"
          ? obj.retry_after
          : Number(res.headers.get("Retry-After") ?? "60") || 60;
      return {
        kind: "live",
        status: 429,
        ms,
        body,
        raw,
        citations: [],
        error: `HTTP 429 · try again in ${retryAfter} s`,
      };
    }

    if (res.status >= 400) {
      const errMsg =
        typeof obj.error === "string"
          ? obj.error
          : typeof (obj.error as { message?: unknown })?.message === "string"
            ? String((obj.error as { message: string }).message)
            : `HTTP ${res.status}`;
      return {
        kind: "live",
        status: res.status,
        ms,
        body,
        raw,
        citations: [],
        error: `HTTP ${res.status} · ${errMsg}`,
      };
    }

    if (obj.jsonrpc !== "2.0") {
      return { kind: "no-worker", status: res.status, body };
    }

    if (obj.error && typeof obj.error === "object") {
      const msg = String((obj.error as { message?: unknown }).message ?? "JSON-RPC error");
      return {
        kind: "live",
        status: res.status,
        ms,
        body,
        raw,
        citations: [],
        error: `JSON-RPC error · ${msg}`,
      };
    }

    return {
      kind: "live",
      status: res.status,
      ms,
      body,
      raw,
      citations: extractCitations(obj),
    };
  } catch {
    return { kind: "no-worker", status: null, body };
  } finally {
    clearTimeout(timeoutId);
  }
}
