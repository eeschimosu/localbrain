import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchDoc,
  fetchEval,
  fetchGraph,
  fetchHealth,
  fetchInbox,
  fetchTasks,
  searchDocs,
} from "./api.ts";
import { DocReader } from "./components/DocReader.tsx";
import { GraphCanvas } from "./components/GraphCanvas.tsx";
import { HealthPanel } from "./components/HealthPanel.tsx";
import { SyncSecurityPanel } from "./components/SyncSecurityPanel.tsx";
import type {
  DocPayload,
  EvalReport,
  GraphData,
  HealthReport,
  SearchHit,
  TaskItem,
} from "./types.ts";

type TabId = "search" | "graph" | "sync" | "health";

export function App() {
  const [tab, setTab] = useState<TabId>("search");
  const [query, setQuery] = useState("hosted vector database");
  const [scope, setScope] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [noVectors, setNoVectors] = useState(false);

  const [hits, setHits] = useState<SearchHit[]>([]);
  const [elapsedMs, setElapsedMs] = useState<number>(0);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [docPayload, setDocPayload] = useState<DocPayload | null>(null);
  const [docErrorPath, setDocErrorPath] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthReport | null>(null);
  const [graph, setGraph] = useState<GraphData>({ nodes: [], edges: [] });
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [inbox, setInbox] = useState<Array<{ name: string; path: string }>>([]);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);

  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const loadMetadata = useCallback(async () => {
    const [h, g, t, i] = await Promise.all([
      fetchHealth(),
      fetchGraph(),
      fetchTasks(),
      fetchInbox(),
    ]);
    setHealth(h);
    setGraph(g);
    setTasks(t.tasks);
    setInbox(i.entries);
    try {
      const ev = await fetchEval();
      setEvalReport(ev);
    } catch {
      setEvalReport(null);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([fetchHealth(), fetchGraph(), fetchTasks(), fetchInbox()]).then(([h, g, t, i]) => {
      if (cancelled) return;
      setHealth(h);
      setGraph(g);
      setTasks(t.tasks);
      setInbox(i.entries);
    });
    fetchEval()
      .then((ev) => {
        if (!cancelled) setEvalReport(ev);
      })
      .catch(() => {
        if (!cancelled) setEvalReport(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (
        e.key === "/" &&
        document.activeElement?.tagName !== "INPUT" &&
        document.activeElement?.tagName !== "TEXTAREA"
      ) {
        e.preventDefault();
        setTab("search");
        searchInputRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        const res = await searchDocs({ q: query, scope, asOf, noVectors });
        if (!active) return;
        setElapsedMs(res.elapsed_ms);
        if (res.hits.length > 0) {
          setHits(res.hits);
          setSelectedPath((prev) =>
            prev && res.hits.some((h) => h.path === prev) ? prev : (res.hits[0]?.path ?? null),
          );
        } else if (!query.trim() && res.all_docs) {
          const fallbackHits: SearchHit[] = res.all_docs.map((n) => ({
            path: n.id,
            line: 1,
            scope: n.scope,
            title: n.title,
            description: `${n.scope} note`,
            updated: n.updated,
            score: 0,
            arms: [],
            status: n.status,
            proposed: false,
            as_of: "",
            valid_from: n.updated,
            superseded_by: n.superseded_by,
            provenance: "",
            tags: n.tags,
            snippet: n.id,
          }));
          setHits(fallbackHits);
          setSelectedPath((prev) => prev ?? fallbackHits[0]?.path ?? null);
        } else {
          setHits([]);
        }
      } catch {
        if (active) setHits([]);
      }
    }, 60);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [query, scope, asOf, noVectors]);

  useEffect(() => {
    if (!selectedPath) {
      return;
    }
    let active = true;
    fetchDoc(selectedPath)
      .then((data) => {
        if (active) {
          setDocPayload(data);
          setDocErrorPath(null);
        }
      })
      .catch(() => {
        if (active) {
          setDocPayload(null);
          setDocErrorPath(selectedPath);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedPath]);

  const activeHit = hits.find((h) => h.path === selectedPath) ?? null;
  const visiblePayload = selectedPath && docPayload?.doc.path === selectedPath ? docPayload : null;
  const isDocLoading = Boolean(selectedPath) && !visiblePayload && docErrorPath !== selectedPath;

  function openNote(path: string) {
    setSelectedPath(path);
    setTab("search");
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <svg viewBox="0 0 64 64" fill="none" aria-hidden="true">
            <rect width="64" height="64" rx="14" fill="#0E1116" />
            <path d="M21 18V46" stroke="#F5F4EF" strokeWidth="4.5" strokeLinecap="round" />
            <path
              d="M21 37C21 29 43 32 43 22"
              stroke="#F5F4EF"
              strokeWidth="4.5"
              strokeLinecap="round"
            />
            <circle cx="21" cy="18" r="4.5" fill="#F5F4EF" />
            <circle cx="21" cy="46" r="4" fill="#0E1116" stroke="#F5F4EF" strokeWidth="3" />
            <circle cx="43" cy="21" r="6.5" fill="#E8471E" />
          </svg>
          <span>localbrain explorer</span>
        </div>

        <nav className="nav-tabs" role="tablist" aria-label="Explorer views">
          {(
            [
              ["search", "Search"],
              ["graph", "Graph"],
              ["sync", "Sync & Inbox"],
              ["health", "Health"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              className="nav-tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="status-line">
          <span
            className={`verdict-dot ${
              health?.verdict === "FAIL" ? "fail" : health?.verdict === "WARN" ? "warn" : ""
            }`}
          />
          <span>
            {health
              ? `${health.stats.total_docs} notes · ${health.stats.embed_backend}`
              : "connecting..."}
          </span>
        </div>
      </header>

      {tab === "search" && (
        <main className="workspace">
          <aside className="sidebar-pane" aria-label="Search results">
            <div className="search-controls">
              <div className="search-input-wrap">
                <input
                  ref={searchInputRef}
                  type="search"
                  className="search-input"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search notes, decisions, tasks (press /)"
                  aria-label="Search brain vault"
                />
                <span className="search-timing">{elapsedMs.toFixed(1)} ms</span>
              </div>

              <div className="filter-row">
                <select
                  className="filter-select"
                  value={scope}
                  onChange={(e) => setScope(e.target.value)}
                  aria-label="Scope filter"
                >
                  <option value="all">All scopes</option>
                  <option value="wiki">Wiki</option>
                  <option value="memory">Memory</option>
                  <option value="tasks">Tasks</option>
                </select>

                <div className="mode-toggle" role="group" aria-label="Retrieval mode">
                  <button
                    type="button"
                    aria-pressed={!noVectors}
                    onClick={() => setNoVectors(false)}
                  >
                    Hybrid
                  </button>
                  <button type="button" aria-pressed={noVectors} onClick={() => setNoVectors(true)}>
                    BM25
                  </button>
                </div>

                <input
                  type="date"
                  className="date-input"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                  aria-label="Time-travel as-of date"
                  title="Time-travel supersession (--as-of)"
                />
              </div>
            </div>

            <ul className="results-list">
              {hits.length === 0 ? (
                <li
                  style={{
                    padding: "1.25rem",
                    color: "var(--ink-muted)",
                    fontSize: "var(--text-sm)",
                  }}
                >
                  No matching notes found.
                </li>
              ) : (
                hits.map((hit) => (
                  <li className="result-item" key={hit.path}>
                    <button
                      type="button"
                      className="result-btn"
                      aria-current={hit.path === selectedPath ? "true" : undefined}
                      onClick={() => setSelectedPath(hit.path)}
                    >
                      <span className="result-title">{hit.title}</span>
                      <span className="result-path">
                        {hit.path}
                        {hit.line ? `:${hit.line}` : ""}
                      </span>
                      <span className="result-snippet">{hit.snippet}</span>
                      <span className="result-meta">
                        <span>{hit.arms.join("+") || hit.scope}</span>
                        {hit.superseded_by ? (
                          <span className="superseded-note">superseded</span>
                        ) : (
                          <span>{hit.updated}</span>
                        )}
                      </span>
                    </button>
                  </li>
                ))
              )}
            </ul>
          </aside>

          <DocReader
            payload={visiblePayload}
            activeHit={activeHit}
            loading={isDocLoading}
            onSelectPath={openNote}
          />
        </main>
      )}

      {tab === "graph" && (
        <GraphCanvas graph={graph} selectedPath={selectedPath} onSelect={openNote} />
      )}
      {tab === "sync" && (
        <SyncSecurityPanel
          health={health}
          tasks={tasks}
          inbox={inbox}
          onProposalCreated={() => void loadMetadata()}
        />
      )}
      {tab === "health" && <HealthPanel health={health} evalReport={evalReport} />}
    </div>
  );
}
