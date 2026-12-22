import { useState } from "react";
import { submitProposal } from "../api.ts";
import type { HealthReport, TaskItem } from "../types.ts";

interface Props {
  health: HealthReport | null;
  tasks: TaskItem[];
  inbox: Array<{ name: string; path: string }>;
  onProposalCreated: () => void;
}

export function SyncSecurityPanel({ health, tasks, inbox, onProposalCreated }: Props) {
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("decision");
  const [body, setBody] = useState("");
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await submitProposal({ title, body, kind });
      setFeedback({ ok: true, msg: `Quarantined to ${res.path} (secret guard passed)` });
      setTitle("");
      setBody("");
      onProposalCreated();
    } catch (err) {
      setFeedback({
        ok: false,
        msg: err instanceof Error ? err.message : "Proposal blocked",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="panel-container">
      <div className="panel-header">
        <h1>Sync, task leases, and inbox proposals</h1>
        <span className="mono" style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)" }}>
          branch: {health?.git.branch ?? "none"} · gitleaks:{" "}
          {health?.security.gitleaks_installed ? "installed" : "builtin-only"}
        </span>
      </div>

      <div className="split-grid">
        <section className="section-block">
          <h2>Propose note to inbox (secret-scanned)</h2>
          <p style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)", marginTop: 0 }}>
            Agent and companion writes land in inbox/ and pass both built-in regex and gitleaks
            scanning. Try pasting a synthetic token to verify rejection.
          </p>
          <form className="form-stack" onSubmit={handleSubmit}>
            <input
              type="text"
              placeholder="Note title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value)}
              aria-label="Proposal kind"
            >
              <option value="decision">Decision</option>
              <option value="fact">Fact</option>
              <option value="correction">Correction</option>
              <option value="preference">Preference</option>
              <option value="note">Note</option>
            </select>
            <textarea
              rows={4}
              placeholder="Markdown body (use op:// references, never raw credentials)"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              required
            />
            <button type="submit" className="primary-btn" disabled={submitting}>
              {submitting ? "Scanning..." : "Scan and propose"}
            </button>
            {feedback && (
              <div className={feedback.ok ? "feedback-ok" : "feedback-err"} role="status">
                {feedback.msg}
              </div>
            )}
          </form>
        </section>

        <section className="section-block">
          <h2>Pending inbox queue ({inbox.length})</h2>
          {inbox.length === 0 ? (
            <p style={{ color: "var(--ink-muted)", fontSize: "var(--text-sm)" }}>Inbox is clear.</p>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>State</th>
                </tr>
              </thead>
              <tbody>
                {inbox.map((entry) => (
                  <tr key={entry.path}>
                    <td className="mono">{entry.name}</td>
                    <td>Awaiting review</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <h2 style={{ marginTop: "1.5rem" }}>Active task leases ({tasks.length})</h2>
          <table className="data-table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Owner</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((task) => (
                <tr key={task.slug}>
                  <td className="mono">{task.slug}</td>
                  <td className="mono">{task.owner || "unclaimed"}</td>
                  <td>{task.lease_active ? "leased" : task.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
