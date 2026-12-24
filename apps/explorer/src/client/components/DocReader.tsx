import type { DocPayload, GraphNode, SearchHit } from "../types.ts";

interface Props {
  payload: DocPayload | null;
  activeHit: SearchHit | null;
  graphNode?: GraphNode | null;
  loading: boolean;
  error?: string | null;
  onSelectPath: (path: string) => void;
}

export function DocReader({ payload, activeHit, graphNode, loading, error, onSelectPath }: Props) {
  if (loading) {
    return (
      <div className="main-pane">
        <p className="muted-copy">Loading note from local vault...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="main-pane">
        <div className="feedback-err" role="alert">
          {error}
        </div>
      </div>
    );
  }

  if (!payload) {
    return (
      <div className="main-pane">
        <p className="muted-copy">
          Select a note on the left to inspect its contents and wikilinks.
        </p>
      </div>
    );
  }

  const { doc, links } = payload;
  const displayTitle = activeHit?.title ?? graphNode?.title ?? doc.path;
  const displayUpdated = activeHit?.updated || graphNode?.updated || "";
  const supersededBy = activeHit?.superseded_by ?? graphNode?.superseded_by ?? null;

  return (
    <article className="main-pane">
      <header className="doc-header">
        <h1 className="doc-title">{displayTitle}</h1>
        <div className="doc-meta-bar">
          <span>{doc.path}</span>
          <span>{doc.total_lines} lines</span>
          {displayUpdated && <span>updated {displayUpdated}</span>}
          {activeHit?.arms.length ? <span>arms: {activeHit.arms.join("+")}</span> : null}
        </div>
      </header>

      {supersededBy && (
        <div className="supersession-banner" role="status">
          <span>This decision was superseded by a newer note.</span>
          <button type="button" className="link-btn" onClick={() => onSelectPath(supersededBy)}>
            Open {supersededBy}
          </button>
        </div>
      )}

      <pre className="doc-body">{doc.content}</pre>

      <section className="links-section" aria-label="Wikilinks">
        <div className="links-col">
          <h3>Outgoing wikilinks ({links.outgoing.length})</h3>
          {links.outgoing.length === 0 ? (
            <p className="muted-copy small-copy">None</p>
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
                    <span className="mono muted-copy">[[{item.target}]] (unresolved)</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="links-col">
          <h3>Incoming backlinks ({links.incoming.length})</h3>
          {links.incoming.length === 0 ? (
            <p className="muted-copy small-copy">None</p>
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
