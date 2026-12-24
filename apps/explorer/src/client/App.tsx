import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  fetchDoc,
  fetchEval,
  fetchGraph,
  fetchHealth,
  fetchInbox,
  fetchTasks,
  getStoredToken,
  searchDocs,
  setStoredToken,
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
type ThemeMode = "light" | "dark";

function readInitialTheme(): ThemeMode {
  try {
    return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export function App() {
  const [tab, setTab] = useState<TabId>("search");
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);
  const [query, setQuery] = useState("hosted vector database");
  const [scope, setScope] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [noVectors, setNoVectors] = useState(false);

  const [hits, setHits] = useState<SearchHit[]>([]);
  const [elapsedMs, setElapsedMs] = useState<number>(0);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [docPayload, setDocPayload] = useState<DocPayload | null>(null);
  const [docError, setDocError] = useState<{ path: string; msg: string } | null>(null);

  const [health, setHealth] = useState<HealthReport | null>(null);
  const [graph, setGraph] = useState<GraphData>({ nodes: [], edges: [] });
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [inbox, setInbox] = useState<Array<{ name: string; path: string }>>([]);
  const [evalReport, setEvalReport] = useState<EvalReport | null>(null);

  const [loadError, setLoadError] = useState<string | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [tokenInput, setTokenInput] = useState(getStoredToken);
  const [reloadNonce, setReloadNonce] = useState(0);

  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const pendingFocusRef = useRef(false);
  const readerWrapRef = useRef<HTMLDivElement | null>(null);

  function toggleTheme() {
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", next === "dark" ? "#0e1116" : "#f5f4ef");
    try {
      localStorage.setItem("localbrain-theme", next);
    } catch {
      // Ignore storage errors
    }
  }

  const loadMetadata = useCallback(async () => {
    try {
      const [h, g, t, i] = await Promise.all([
        fetchHealth(),
        fetchGraph(),
        fetchTasks(),
        fetchInbox(),
      ]);
      setLoadError(null);
      setHealth(h);
      setGraph(g);
      setTasks(t.tasks);
      setInbox(i.entries);
      setAuthRequired(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthRequired(true);
        setLoadError("Authentication required. Enter your LOCALBRAIN_EXPLORER_TOKEN to unlock.");
      } else {
        setLoadError(err instanceof Error ? err.message : "Failed to connect to Explorer API.");
      }
      return;
    }

    try {
      const ev = await fetchEval();
      setEvalReport(ev);
    } catch {
      setEvalReport(null);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([fetchHealth(), fetchGraph(), fetchTasks(), fetchInbox()])
      .then(([h, g, t, i]) => {
        if (!active) return;
        setLoadError(null);
        setHealth(h);
        setGraph(g);
        setTasks(t.tasks);
        setInbox(i.entries);
        setAuthRequired(false);
        return fetchEval()
          .then((ev) => {
            if (active) setEvalReport(ev);
          })
          .catch(() => {
            if (active) setEvalReport(null);
          });
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          setAuthRequired(true);
          setLoadError("Authentication required. Enter your LOCALBRAIN_EXPLORER_TOKEN to unlock.");
        } else {
          setLoadError(err instanceof Error ? err.message : "Failed to connect to Explorer API.");
        }
      });
    return () => {
      active = false;
    };
  }, [reloadNonce]);

  useEffect(() => {
    if (tab === "search" && pendingFocusRef.current) {
      pendingFocusRef.current = false;
      searchInputRef.current?.focus();
    }
  }, [tab]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = document.activeElement?.tagName;
      const inField = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "/" && !inField) {
        e.preventDefault();
        if (tab !== "search") {
          pendingFocusRef.current = true;
          setTab("search");
        } else {
          searchInputRef.current?.focus();
        }
        return;
      }
      if (
        tab === "search" &&
        !inField &&
        hits.length > 0 &&
        (e.key === "ArrowDown" || e.key === "ArrowUp")
      ) {
        e.preventDefault();
        const curIdx = hits.findIndex((h) => h.path === selectedPath);
        const delta = e.key === "ArrowDown" ? 1 : -1;
        const nextIdx = curIdx < 0 ? 0 : (curIdx + delta + hits.length) % hits.length;
        const nextHit = hits[nextIdx];
        if (nextHit) setSelectedPath(nextHit.path);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [tab, hits, selectedPath]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        const res = await searchDocs({ q: query, scope, asOf, noVectors });
        if (!active) return;
        setSearchError(null);
        setAuthRequired(false);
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
          setSelectedPath(null);
        }
      } catch (err) {
        if (!active) return;
        setHits([]);
        if (err instanceof ApiError && err.status === 401) {
          setAuthRequired(true);
          setSearchError("Unauthorized (401). Enter your Bearer token above.");
        } else {
          setSearchError(err instanceof Error ? err.message : "Search request failed.");
        }
      }
    }, 60);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [query, scope, asOf, noVectors, reloadNonce]);

  useEffect(() => {
    if (!selectedPath) {
      return;
    }
    let active = true;
    fetchDoc(selectedPath)
      .then((data) => {
        if (active) {
          setDocPayload(data);
          setDocError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setDocPayload(null);
          setDocError({
            path: selectedPath,
            msg: err instanceof Error ? err.message : "Failed to load note.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [selectedPath, reloadNonce]);

  const activeHit = hits.find((h) => h.path === selectedPath) ?? null;
  const activeGraphNode = graph.nodes.find((n) => n.id === selectedPath) ?? null;
  const visiblePayload = selectedPath && docPayload?.doc.path === selectedPath ? docPayload : null;
  const activeDocError = selectedPath && docError?.path === selectedPath ? docError.msg : null;
  const isDocLoading = Boolean(selectedPath) && !visiblePayload && !activeDocError;

  function openNote(path: string, scrollOnMobile = false) {
    setSelectedPath(path);
    setTab("search");
    if (scrollOnMobile && window.innerWidth <= 860) {
      window.setTimeout(() => {
        readerWrapRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 60);
    }
  }

  function handleTokenSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStoredToken(tokenInput);
    setReloadNonce((n) => n + 1);
  }

  const dotClass = !health
    ? loadError
      ? "fail"
      : "pending"
    : health.verdict === "FAIL"
      ? "fail"
      : health.verdict === "WARN"
        ? "warn"
        : "ok";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-group">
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
          {health?.root && (
            <span className="vault-root" title={health.root}>
              {health.root}
            </span>
          )}
        </div>

        <nav className="nav-tabs" aria-label="Explorer views">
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
              className="nav-tab"
              aria-current={tab === id ? "page" : undefined}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>

        <div className="topbar-right">
          <button
            type="button"
            className="status-btn"
            onClick={() => setTab("health")}
            title={
              health
                ? `Vault verdict: ${health.verdict} (${health.warnings.length} warnings, ${health.failures.length} failures)`
                : "Inspect vault health"
            }
          >
            <span className={`verdict-dot ${dotClass}`} />
            <span className="status-text">
              {health
                ? `${health.verdict} · ${health.stats.total_docs} notes · ${health.stats.embed_backend}`
                : loadError
                  ? "API error"
                  : "connecting..."}
            </span>
          </button>

          <button
            type="button"
            className="theme-btn"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          >
            {theme === "dark" ? "Light" : "Dark"}
          </button>
        </div>
      </header>

      {(loadError || authRequired) && (
        <div className="api-banner" role="alert">
          <div className="api-banner__row">
            <span>{loadError ?? "Explorer API requires a Bearer token."}</span>
            {!authRequired && (
              <button
                type="button"
                className="secondary-btn"
                onClick={() => setReloadNonce((n) => n + 1)}
              >
                Retry
              </button>
            )}
          </div>
          {authRequired && (
            <form className="token-form" onSubmit={handleTokenSubmit}>
              <label htmlFor="explorer-token-input" className="sr-only">
                Explorer Bearer Token
              </label>
              <input
                id="explorer-token-input"
                type="password"
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Paste LOCALBRAIN_EXPLORER_TOKEN"
                required
              />
              <button type="submit" className="primary-btn">
                Unlock
              </button>
            </form>
          )}
        </div>
      )}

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

                <label className="date-label">
                  <span>As of</span>
                  <input
                    type="date"
                    className="date-input"
                    value={asOf}
                    onChange={(e) => setAsOf(e.target.value)}
                    title="Time-travel supersession (--as-of)"
                  />
                </label>
              </div>
            </div>

            <ul className="results-list">
              {searchError ? (
                <li className="empty-state empty-state--err">
                  <p>{searchError}</p>
                  <button
                    type="button"
                    className="secondary-btn"
                    onClick={() => setReloadNonce((n) => n + 1)}
                  >
                    Retry
                  </button>
                </li>
              ) : hits.length === 0 ? (
                <li className="empty-state">No matching notes found.</li>
              ) : (
                hits.map((hit) => (
                  <li className="result-item" key={hit.path}>
                    <button
                      type="button"
                      className="result-btn"
                      aria-current={hit.path === selectedPath ? "true" : undefined}
                      onClick={() => openNote(hit.path, true)}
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

          <div ref={readerWrapRef} className="reader-wrap">
            <DocReader
              payload={visiblePayload}
              activeHit={activeHit}
              graphNode={activeGraphNode}
              loading={isDocLoading}
              error={activeDocError}
              onSelectPath={(path) => openNote(path, true)}
            />
          </div>
        </main>
      )}

      {tab === "graph" && (
        <GraphCanvas
          graph={graph}
          selectedPath={selectedPath}
          onSelect={(path) => openNote(path, true)}
        />
      )}
      {tab === "sync" && (
        <SyncSecurityPanel
          health={health}
          tasks={tasks}
          inbox={inbox}
          loadError={loadError}
          onProposalCreated={() => void loadMetadata()}
        />
      )}
      {tab === "health" && <HealthPanel health={health} evalReport={evalReport} />}
    </div>
  );
}
