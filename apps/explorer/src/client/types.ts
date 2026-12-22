export interface SearchHit {
  path: string;
  line: number | null;
  scope: string;
  title: string;
  description: string;
  updated: string;
  score: number;
  arms: string[];
  status: string;
  proposed: boolean;
  as_of: string;
  valid_from: string;
  superseded_by: string | null;
  provenance: string;
  tags: string[];
  snippet: string;
}

export interface GraphNode {
  id: string;
  title: string;
  scope: string;
  status: string;
  updated: string;
  superseded_by: string | null;
  tags: string[];
}

export interface GraphEdge {
  source: string;
  target: string;
  kind: "wikilink" | "supersedes";
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface DocPayload {
  doc: {
    path: string;
    type: string;
    start_line: number;
    end_line: number;
    total_lines: number;
    content: string;
    note: string;
  };
  links: {
    page: string;
    resolved: string | null;
    incoming: Array<{ source: string; target: string }>;
    outgoing: Array<{ target: string; resolved: string | null }>;
  };
}

export interface TaskItem {
  slug: string;
  path: string;
  title: string;
  status: string;
  owner: string;
  lease_until: string;
  lease_active: boolean;
  updated: string;
  description: string;
}

export interface HealthReport {
  verdict: "OK" | "WARN" | "FAIL";
  root: string;
  name: string;
  stats: {
    total_docs: number;
    scopes: Record<string, number>;
    vector_docs: number;
    vector_chunks: number;
    vector_coverage: number;
    links_total: number;
    links_resolved: number;
    links_resolution_rate: number;
    db_bytes: number;
    wal_bytes: number;
    last_update: string;
    embed_backend: string;
    index_path: string;
  };
  lint_summary: {
    missing_status: number;
    missing_updated: number;
    dangling_supersession: number;
    unresolved_links: number;
    duplicate_topics: number;
  };
  git: {
    is_git: boolean;
    branch: string | null;
    dirty_files: string[];
    remotes: Array<{ name: string; url: string }>;
    ahead: number;
    behind: number;
    last_commit?: string;
  };
  security: {
    gitleaks_installed: boolean;
    gitleaks_path: string | null;
    builtin_secret_guard: boolean;
  };
  embed_daemon_alive: boolean;
  inbox_pending: number;
  warnings: string[];
  failures: string[];
}

export interface EvalReport {
  total: number;
  hit_at_1: number;
  hit_at_k: number;
  k: number;
  hit_at_1_rate: number;
  hit_at_k_rate: number;
  p50_ms: number;
  p95_ms: number;
  p95_budget_ms: number;
  within_budget: boolean;
  embed_backend: string;
  details: Array<{
    id: string;
    query: string;
    hit_at_1: boolean;
    hit_at_k: boolean;
    latency_ms: number;
    top_paths: string[];
  }>;
}
