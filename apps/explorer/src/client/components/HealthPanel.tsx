import type { EvalReport, HealthReport } from "../types.ts";

interface Props {
  health: HealthReport | null;
  evalReport: EvalReport | null;
}

export function HealthPanel({ health, evalReport }: Props) {
  if (!health) {
    return (
      <div className="panel-container">
        <p style={{ color: "var(--ink-muted)" }}>Loading diagnostics...</p>
      </div>
    );
  }

  return (
    <div className="panel-container">
      <div className="panel-header">
        <h1>Vault health and recall benchmark</h1>
        <span className="mono" style={{ fontSize: "var(--text-sm)", color: "var(--ink-muted)" }}>
          verdict: {health.verdict} · backend: {health.stats.embed_backend}
        </span>
      </div>

      <div className="metrics-row">
        <div className="metric-cell">
          <div className="metric-label">Indexed notes</div>
          <div className="metric-value">{health.stats.total_docs}</div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Vector coverage</div>
          <div className="metric-value">{Math.round(health.stats.vector_coverage * 100)}%</div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Resolved wikilinks</div>
          <div className="metric-value">
            {Math.round(health.stats.links_resolution_rate * 100)}%
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Eval p95 latency</div>
          <div className="metric-value">{evalReport ? `${evalReport.p95_ms} ms` : "n/a"}</div>
        </div>
      </div>

      <div className="split-grid">
        <section className="section-block">
          <h2>Diagnostics and security checks</h2>
          <table className="data-table">
            <tbody>
              <tr>
                <th>Vault root</th>
                <td className="mono">{health.root}</td>
              </tr>
              <tr>
                <th>Index size</th>
                <td className="mono">{Math.round(health.stats.db_bytes / 1024)} KiB</td>
              </tr>
              <tr>
                <th>Gitleaks CLI</th>
                <td className="mono">
                  {health.security.gitleaks_installed ? "verified" : "missing (regex fallback)"}
                </td>
              </tr>
              <tr>
                <th>Unresolved links</th>
                <td className="mono">{health.lint_summary.unresolved_links}</td>
              </tr>
              <tr>
                <th>Dangling supersessions</th>
                <td className="mono">{health.lint_summary.dangling_supersession}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <section className="section-block">
          <h2>Certified recall eval</h2>
          {evalReport ? (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Top-3</th>
                  <th>Latency</th>
                </tr>
              </thead>
              <tbody>
                {evalReport.details.map((row) => (
                  <tr key={row.id}>
                    <td className="mono">{row.id}</td>
                    <td>{row.hit_at_k ? "pass" : "miss"}</td>
                    <td className="mono">{row.latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)" }}>
              No eval/recall.json configured.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}
