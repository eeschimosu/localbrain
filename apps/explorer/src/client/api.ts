import type {
  DocPayload,
  EvalReport,
  GraphData,
  HealthReport,
  SearchHit,
  TaskItem,
} from "./types.ts";

const TOKEN_STORAGE_KEY = "localbrain-explorer-token";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getStoredToken(): string {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setStoredToken(token: string): void {
  try {
    if (token.trim()) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token.trim());
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init?.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(url, { ...init, headers });
  let data: (T & { error?: string }) | null = null;
  try {
    data = (await res.json()) as T & { error?: string };
  } catch {
    data = null;
  }
  if (!res.ok) {
    throw new ApiError(data?.error ?? `Request failed (${res.status})`, res.status);
  }
  return data as T;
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
