import type {
  DocPayload,
  EvalReport,
  GraphData,
  HealthReport,
  SearchHit,
  TaskItem,
} from "./types.ts";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const data = (await res.json()) as T & { error?: string };
  if (!res.ok) {
    throw new Error(data.error ?? `Request failed (${res.status})`);
  }
  return data;
}

export function fetchHealth(): Promise<HealthReport> {
  return fetchJson<HealthReport>("/api/health");
}

export function fetchGraph(): Promise<GraphData> {
  return fetchJson<GraphData>("/api/graph");
}

export function searchDocs(params: {
  q: string;
  scope?: string;
  asOf?: string;
  noVectors?: boolean;
}): Promise<{
  query: string;
  elapsed_ms: number;
  hits: SearchHit[];
  all_docs?: GraphData["nodes"];
}> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.scope && params.scope !== "all") qs.set("scope", params.scope);
  if (params.asOf) qs.set("as_of", params.asOf);
  if (params.noVectors) qs.set("no_vectors", "1");
  return fetchJson(`/api/search?${qs.toString()}`);
}

export function fetchDoc(path: string): Promise<DocPayload> {
  return fetchJson<DocPayload>(`/api/doc?path=${encodeURIComponent(path)}`);
}

export function fetchTasks(): Promise<{ tasks: TaskItem[] }> {
  return fetchJson("/api/tasks");
}

export function fetchInbox(): Promise<{ entries: Array<{ name: string; path: string }> }> {
  return fetchJson("/api/inbox");
}

export function submitProposal(payload: {
  title: string;
  body: string;
  kind: string;
}): Promise<{ ok: boolean; path: string }> {
  return fetchJson("/api/propose", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchEval(): Promise<EvalReport> {
  return fetchJson<EvalReport>("/api/eval");
}
