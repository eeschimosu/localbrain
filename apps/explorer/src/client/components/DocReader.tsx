import type { DocPayload, SearchHit } from "../types.ts";

interface Props {
  payload: DocPayload | null;
  activeHit: SearchHit | null;
  loading: boolean;
  onSelectPath: (path: string) => void;
}

export function DocReader({ payload, activeHit, loading, onSelectPath }: Props) {
  if (loading) {
    return (
      <div className="main-pane">
        <p style={{ color: "var(--ink-muted)" }}>Loading note from local vault...</p>
      </div>
    );
  }

  if (!payload) {
    return (
      <div className="main-pane">
        <p style={{ color: "var(--ink-muted)" }}>
          Select a note on the left to inspect its contents and wikilinks.
        </p>
      </div>
    );
  }

  const { doc, links } = payload;

  return (
    <article className="main-pane">
      <header className="doc-header">
        <h1 className="doc-title">{activeHit?.title ?? doc.path}</h1>
        <div className="doc-meta-bar">
          <span>{doc.path}</span>
          <span>{doc.total_lines} lines</span>
          {activeHit?.updated && <span>updated {activeHit.updated}</span>}
          {activeHit?.arms.length ? <span>arms: {activeHit.arms.join("+")}</span> : null}
        </div>
      </header>

      {activeHit?.superseded_by && (
        <div className="supersession-banner" role="status">
          <span>This decision was superseded by a newer note.</span>
          <button
            type="button"
            className="link-btn"
            onClick={() => onSelectPath(activeHit.superseded_by!)}
          >
            Open {activeHit.superseded_by}
          </button>
        </div>
      )}

      <pre className="doc-body">{doc.content}</pre>

      <section className="links-section" aria-label="Wikilinks">
        <div className="links-col">
          <h3>Outgoing wikilinks ({links.outgoing.length})</h3>
          {links.outgoing.length === 0 ? (
            <p style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)", margin: 0 }}>None</p>
          ) : (
            <ul className="links-list">
              {links.outgoing.map((item) => (
                <li key={`${item.target}-${item.resolved ?? ""}`}>
                  {item.resolved ? (
                    <button
                      type="button"
                      className="link-btn mono"
                      onClick={() => onSelectPath(item.resolved!)}
                    >
                      [[{item.target}]]
                    </button>
                  ) : (
                    <span className="mono" style={{ color: "var(--ink-muted)" }}>
                      [[{item.target}]] (unresolved)
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="links-col">
          <h3>Incoming backlinks ({links.incoming.length})</h3>
          {links.incoming.length === 0 ? (
            <p style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)", margin: 0 }}>None</p>
          ) : (
            <ul className="links-list">
              {links.incoming.map((item) => (
                <li key={item.source}>
                  <button
                    type="button"
                    className="link-btn mono"
                    onClick={() => onSelectPath(item.source)}
                  >
                    {item.source}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </article>
  );
}
