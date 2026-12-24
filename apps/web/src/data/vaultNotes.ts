import history from "./vaultHistory.json" with { type: "json" };

export const VAULT_NOTES = history.notes as Record<string, string>;
export const SUPERSESSION = history.supersession;

const CITE_STOPWORDS = new Set(
  "a an the and or but if then than so to of in on at by for from with without into onto over under about above after before again all also am any are as be been being both can could did do does doing done down each few further had has have having he her here hers him his how i im ive id me my myself no nor not now off once only other our ours out own same she should some such that thats their theirs them there these they this those through too until up very was we were what whats when where which while who whom why will would you your yours yes yeah ok okay sure please thanks thank let lets just like get got make made need needs want see look check run add fix new old more less much many still really maybe think thing things know way it its is going go one two us dont didnt doesnt isnt arent wasnt cant wont should shouldnt right well even ever every via per today currently time something anything everything using".split(
    " ",
  ),
);

/**
 * Port of `_find_best_line` from packages/engine/src/localbrain/index.py.
 * Skips YAML frontmatter, ranks body lines by distinct query-term hits, and
 * falls back to the first non-heading prose line.
 */
export function citationLine(path: string, query: string): number | null {
  const text = VAULT_NOTES[path];
  if (!text) return null;
  const lines = text.split("\n");
  let bodyStartIdx = 0;
  if (lines[0]?.trim() === "---") {
    const closeIdx = lines.indexOf("---", 1);
    if (closeIdx > 0) bodyStartIdx = closeIdx + 1;
  }

  const phrases: string[] = [];
  const withoutPhrases = query.replace(/"([^"]+)"/g, (_m, p: string) => {
    const clean = p.trim().toLowerCase();
    if (clean) phrases.push(clean);
    return " ";
  });
  const rawTokens = (withoutPhrases.toLowerCase().match(/[a-z0-9]+/g) ?? []).filter(Boolean);
  let terms = rawTokens.filter((t) => t.length > 1 && !CITE_STOPWORDS.has(t));
  if (terms.length === 0 && rawTokens.length > 0) terms = rawTokens;
  const searchTerms = [...terms, ...phrases];

  let bestScore = 0;
  let bestIdx = -1;
  for (let i = bodyStartIdx; i < lines.length; i++) {
    const low = (lines[i] ?? "").toLowerCase();
    if (!low.trim()) continue;
    let score = 0;
    for (const term of searchTerms) {
      if (low.includes(term)) score += 1;
    }
    if (score > bestScore) {
      bestScore = score;
      bestIdx = i;
    }
  }
  if (bestIdx >= 0) return bestIdx + 1;
  for (let i = bodyStartIdx; i < lines.length; i++) {
    const trimmed = (lines[i] ?? "").trim();
    if (trimmed && !trimmed.startsWith("#")) return i + 1;
  }
  return bodyStartIdx + 1;
}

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
