import history from "./vaultHistory.json" with { type: "json" };

export const VAULT_NOTES = history.notes as Record<string, string>;
export const SUPERSESSION = history.supersession;

export interface DiffRow {
  kind: "add" | "del" | "same";
  line: number | null;
  text: string;
}

const escapeHtml = (s: string): string =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** One line of a note as HTML: wikilinks, frontmatter keys and headings get a class, nothing is rewritten. */
export function noteLineHtml(text: string, inFrontmatter = false): string {
  let html = escapeHtml(text);
  if (inFrontmatter) html = html.replace(/^([a-z_]+:)/, '<span class="md-key">$1</span>');
  else if (html.startsWith("#")) html = `<span class="md-h">${html}</span>`;
  return html.replace(/\[\[([^\]]+)\]\]/g, '<span class="md-link">[[$1]]</span>');
}

/** Rows of a unified diff body, one array per hunk, numbered by the new file (old file for deletions). */
export function parseHunks(diff: string[]): DiffRow[][] {
  const hunks: DiffRow[][] = [];
  let oldNo = 0;
  let newNo = 0;
  for (const raw of diff) {
    const head = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(raw);
    if (head) {
      oldNo = Number(head[1]);
      newNo = Number(head[2]);
      hunks.push([]);
      continue;
    }
    const rows = hunks.at(-1);
    if (!rows) continue;
    const text = raw.slice(1);
    if (raw[0] === "+") rows.push({ kind: "add", line: newNo++, text });
    else if (raw[0] === "-") rows.push({ kind: "del", line: oldNo++, text });
    else {
      rows.push({ kind: "same", line: newNo++, text });
      oldNo++;
    }
  }
  return hunks;
}

/** What one machine changed against the common base: removed lines first at their place, then additions. */
function sideDiff(base: string[], side: string[]): DiffRow[] {
  const rows: DiffRow[] = base.map((text) => ({
    kind: side.includes(text) ? "same" : "del",
    line: null,
    text,
  }));
  for (const text of side) if (!base.includes(text)) rows.push({ kind: "add", line: null, text });
  return rows;
}

const { base, ours, theirs, merged } = history.merge;
export const MERGE_DEMO = {
  ours: sideDiff(base, ours),
  theirs: sideDiff(base, theirs),
  merged: merged.map((text): DiffRow => ({ kind: "same", line: null, text })),
};
