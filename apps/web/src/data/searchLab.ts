/**
 * The engine's default retrieval path, running in the visitor's browser.
 *
 * Port of `HashedDenseEmbedder` (packages/engine/src/localbrain/embeddings.py), FTS5 `bm25()` with the
 * porter tokenizer, and the rank fusion in `search_brain` (index.py). searchLab.test.ts checks it
 * against golden values recorded from the Python engine. Its timings are the browser's, not SQLite's.
 */

const DIM = 256;
const RRF_K = 40;
const BM25_RRF_WEIGHT = 1.35;
const CANDIDATES = 60;
/** hashed-256 cosines below this are treated as noise and never ranked. */
export const MIN_COSINE = 0.18;

// ---- BLAKE2b, 4-byte digest, single block (features are always far shorter than 128 bytes) ----

const IV = new Uint32Array([
  0xf3bcc908, 0x6a09e667, 0x84caa73b, 0xbb67ae85, 0xfe94f82b, 0x3c6ef372, 0x5f1d36f1, 0xa54ff53a,
  0xade682d1, 0x510e527f, 0x2b3e6c1f, 0x9b05688c, 0xfb41bd6b, 0x1f83d9ab, 0x137e2179, 0x5be0cd19,
]);
const SIGMA = [
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15],
  [14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3],
  [11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4],
  [7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8],
  [9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13],
  [2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9],
  [12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11],
  [13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10],
  [6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5],
  [10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0],
];
const MIX = [
  [0, 4, 8, 12],
  [1, 5, 9, 13],
  [2, 6, 10, 14],
  [3, 7, 11, 15],
  [0, 5, 10, 15],
  [1, 6, 11, 12],
  [2, 7, 8, 13],
  [3, 4, 9, 14],
];
const MAX_FEATURE_BYTES = 128;
const encoder = new TextEncoder();
const v = new Uint32Array(32);
const m = new Uint32Array(32);

/** v[a] += v[b] + message word, on 64-bit values stored as low/high pairs. */
function add(a: number, b: number, word: number) {
  const lo = v[a]! + v[b]! + (word < 0 ? 0 : m[word]!);
  const hi = v[a + 1]! + v[b + 1]! + (word < 0 ? 0 : m[word + 1]!);
  v[a] = lo;
  v[a + 1] = hi + Math.floor(lo / 0x100000000);
}

/** v[d] = (v[d] ^ v[a]) rotated right by `bits`. */
function xorRotate(d: number, a: number, bits: number) {
  const lo = v[d]! ^ v[a]!;
  const hi = v[d + 1]! ^ v[a + 1]!;
  if (bits === 32) {
    v[d] = hi;
    v[d + 1] = lo;
  } else if (bits === 63) {
    v[d] = (lo << 1) | (hi >>> 31);
    v[d + 1] = (hi << 1) | (lo >>> 31);
  } else {
    v[d] = (lo >>> bits) | (hi << (32 - bits));
    v[d + 1] = (hi >>> bits) | (lo << (32 - bits));
  }
}

/** First 32 bits of `blake2b(text, digest_size=4)`, little endian. */
export function blake2b32(text: string): number {
  const bytes = encoder.encode(text);
  if (bytes.length > MAX_FEATURE_BYTES) throw new RangeError("feature is longer than one block");
  m.fill(0);
  for (let i = 0; i < bytes.length; i += 1) m[i >> 2]! |= bytes[i]! << ((i & 3) * 8);

  const h0 = (IV[0]! ^ 0x01010004) >>> 0; // digest length 4, no key, fanout 1, depth 1
  v.set(IV, 0);
  v.set(IV, 16);
  v[0] = h0;
  v[24]! ^= bytes.length;
  v[28] = ~v[28]!;
  v[29] = ~v[29]!;

  for (let round = 0; round < 12; round += 1) {
    const s = SIGMA[round % 10]!;
    for (let i = 0; i < 8; i += 1) {
      const [a, b, c, d] = MIX[i]!.map((n) => n * 2) as [number, number, number, number];
      add(a, b, s[i * 2]! * 2);
      xorRotate(d, a, 32);
      add(c, d, -1);
      xorRotate(b, c, 24);
      add(a, b, s[i * 2 + 1]! * 2);
      xorRotate(d, a, 16);
      add(c, d, -1);
      xorRotate(b, c, 63);
    }
  }
  return (h0 ^ v[0]! ^ v[16]!) >>> 0;
}

// ---- hashed-256 vectors ----

const featureCache = new Map<string, number>();

function addFeature(vec: Float64Array, feature: string, weight: number) {
  let digest = featureCache.get(feature);
  if (digest === undefined) {
    digest = blake2b32(feature);
    featureCache.set(feature, digest);
  }
  const bucket = (digest & 0xffff) % DIM;
  vec[bucket]! += (digest >>> 16) & 1 ? weight : -weight;
}

export function embed(text: string): Float32Array {
  const vec = new Float64Array(DIM);
  // A pasted 120-character "word" would not fit one hash block, and matches nothing anyway
  const tokens = (text.toLowerCase().match(/[a-z0-9]{2,}/g) ?? []).filter((t) => t.length <= 60);
  tokens.forEach((tok, idx) => {
    addFeature(vec, `w:${tok}`, 2);
    if (tok.length >= 4) addFeature(vec, `p:${tok.slice(0, 4)}`, 1.2);
    for (let i = 0; i + 3 <= tok.length; i += 1) addFeature(vec, `c:${tok.slice(i, i + 3)}`, 0.45);
    const next = tokens[idx + 1];
    if (next) addFeature(vec, `b:${tok}_${next}`, 1.5);
  });
  const norm = Math.hypot(...vec);
  return Float32Array.from(vec, (x) => (norm > 0 ? x / norm : 0));
}

function dot(a: Float32Array, b: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < DIM; i += 1) sum += a[i]! * b[i]!;
  return sum;
}

// ---- Porter stemmer, as used by SQLite's `porter` tokenizer ----

const CONS = "(?:[^aeiou](?:[^aeiouy]*))";
const VOWEL = "(?:[aeiouy][aeiou]*)";
// A leading y is a consonant, so the optional first group may be skipped only before a real vowel
const START = `^(?:${CONS}|(?=[aeiou]))`;
const M_GT_0 = new RegExp(`${START}${VOWEL}${CONS}`);
const M_EQ_1 = new RegExp(`${START}${VOWEL}${CONS}${VOWEL}?$`);
const M_GT_1 = new RegExp(`${START}${VOWEL}${CONS}${VOWEL}${CONS}`);
const HAS_VOWEL = new RegExp(`${START}[aeiouy]`);
const ENDS_CVC = new RegExp(`^${CONS}[aeiouy][^aeiouwxy]$`);

const STEP_2: Array<[string, string]> = [
  ["ational", "ate"],
  ["tional", "tion"],
  ["enci", "ence"],
  ["anci", "ance"],
  ["izer", "ize"],
  ["logi", "log"],
  ["bli", "ble"],
  ["alli", "al"],
  ["entli", "ent"],
  ["eli", "e"],
  ["ousli", "ous"],
  ["ization", "ize"],
  ["ation", "ate"],
  ["ator", "ate"],
  ["alism", "al"],
  ["iveness", "ive"],
  ["fulness", "ful"],
  ["ousness", "ous"],
  ["aliti", "al"],
  ["iviti", "ive"],
  ["biliti", "ble"],
];
const STEP_3: Array<[string, string]> = [
  ["icate", "ic"],
  ["ative", ""],
  ["alize", "al"],
  ["iciti", "ic"],
  ["ical", "ic"],
  ["ful", ""],
  ["ness", ""],
];
const STEP_4 =
  /^(.+?)(ement|ance|ence|able|ible|ment|ant|ent|ism|ate|iti|ous|ive|ize|al|er|ic|ou|(?<=[st])ion)$/;

function replaceSuffix(word: string, rules: Array<[string, string]>): string {
  for (const [suffix, to] of rules) {
    if (!word.endsWith(suffix)) continue;
    const stem = word.slice(0, -suffix.length);
    return M_GT_0.test(stem) ? stem + to : word;
  }
  return word;
}

export function porterStem(word: string): string {
  if (word.length < 3) return word;
  let w = word;

  if (/(ss|i)es$/.test(w)) w = w.slice(0, -2);
  else if (/[^s]s$/.test(w)) w = w.slice(0, -1);

  if (w.endsWith("eed")) {
    if (M_GT_0.test(w.slice(0, -3))) w = w.slice(0, -1);
  } else {
    const stem = /^(.+)(?:ed|ing)$/.exec(w)?.[1];
    if (stem && HAS_VOWEL.test(stem)) {
      w = stem;
      if (/(at|bl|iz)$/.test(w)) w += "e";
      else if (/([^aeiouylsz])\1$/.test(w)) w = w.slice(0, -1);
      else if (ENDS_CVC.test(w)) w += "e";
    }
  }
  if (w.endsWith("y") && HAS_VOWEL.test(w.slice(0, -1))) w = `${w.slice(0, -1)}i`;

  w = replaceSuffix(w, STEP_2);
  w = replaceSuffix(w, STEP_3);

  const four = STEP_4.exec(w);
  if (four && M_GT_1.test(four[1]!)) w = four[1]!;

  if (w.endsWith("e")) {
    const stem = w.slice(0, -1);
    if (M_GT_1.test(stem) || (M_EQ_1.test(stem) && !ENDS_CVC.test(stem))) w = stem;
  }
  if (w.endsWith("ll") && M_GT_1.test(w)) w = w.slice(0, -1);
  return w;
}

// ---- Index ----

export interface LabNote {
  path: string;
  text: string;
}

interface LabDoc {
  path: string;
  name: string;
  title: string;
  supersededBy: string;
  length: number;
  vectors: Float32Array[];
}

export interface LabIndex {
  docs: LabDoc[];
  /** Stem -> [doc number, summed column weight] in note order. */
  postings: Map<string, Array<[number, number]>>;
  averageLength: number;
}

const unquote = (s: string) => s.trim().replace(/^(["'])(.*)\1$/, "$2");
const words = (s: string) => s.toLowerCase().match(/[a-z0-9]+/g) ?? [];

function parseNote({ path, text }: LabNote) {
  const fm = /^---\n([\s\S]*?)\n---\n/.exec(text);
  const meta: Record<string, string> = {};
  for (const line of (fm?.[1] ?? "").split("\n")) {
    const colon = line.indexOf(":");
    if (colon > 0) meta[line.slice(0, colon).trim().toLowerCase()] = unquote(line.slice(colon + 1));
  }
  const body = fm ? text.slice(fm[0].length) : text;
  const name = path.replace(/^.*\//, "").replace(/\.md$/, "");
  const tags = (meta.tags ?? "")
    .replace(/^\[|\]$/g, "")
    .split(",")
    .map((t) => unquote(t).toLowerCase())
    .filter(Boolean);
  return {
    name,
    title: meta.title ?? name,
    description: meta.description ?? "",
    tags,
    body,
    supersededBy: (meta.superseded_by ?? "").replace(/^\[\[|\]\]$/g, ""),
  };
}

/** `chunk_document`: the header plus whole paragraphs, 1,200 characters per chunk. */
function chunk(note: ReturnType<typeof parseNote>): string[] {
  const chunks: string[] = [];
  let current = `${note.title}\n${note.description}\n${note.tags.join(" ")}`.trim();
  for (const raw of note.body.split(/\n\s*\n/)) {
    const para = raw.trim();
    if (!para) continue;
    if (current.length + para.length + 2 <= 1200) current = `${current}\n\n${para}`;
    else {
      chunks.push(current);
      current = para.slice(0, 1200);
    }
  }
  return [...chunks, current].slice(0, 8);
}

export function buildLabIndex(notes: LabNote[]): LabIndex {
  const postings: LabIndex["postings"] = new Map();
  const docs = notes.map((raw, docNo): LabDoc => {
    const note = parseNote(raw);
    const weights = new Map<string, number>();
    let length = 0;
    // Column weights from BM25_WEIGHTS in index.py
    const columns: Array<[string, number]> = [
      [note.name, 8],
      [note.title, 6],
      [note.description, 5],
      [note.tags.join(" "), 4],
      [note.body, 1],
    ];
    for (const [column, weight] of columns) {
      for (const word of words(column)) {
        const stem = porterStem(word);
        weights.set(stem, (weights.get(stem) ?? 0) + weight);
        length += 1;
      }
    }
    for (const [stem, weight] of weights) {
      const list = postings.get(stem);
      if (list) list.push([docNo, weight]);
      else postings.set(stem, [[docNo, weight]]);
    }
    return {
      path: raw.path,
      name: note.name,
      title: note.title,
      supersededBy: note.supersededBy,
      length,
      vectors: chunk(note).map(embed),
    };
  });
  const total = docs.reduce((sum, d) => sum + d.length, 0);
  return { docs, postings, averageLength: total / Math.max(1, docs.length) };
}

// ---- Search ----

export interface LabHit {
  path: string;
  title: string;
  score: number;
  arms: string[];
  /** 1-based keyword rank, or null when no keyword matched. */
  keywordRank: number | null;
  /** Best cosine over the note's chunks, reported even below MIN_COSINE. Null with vectors off. */
  cosine: number | null;
  supersededBy: string | null;
}

const STOPWORDS = new Set(
  "a an the and or but if then than so to of in on at by for from with without into onto over under about above after before again all also am any are as be been being both can could did do does doing done down each few further had has have having he her here hers him his how i im ive id me my myself no nor not now off once only other our ours out own same she should some such that thats their theirs them there these they this those through too until up very was we were what whats when where which while who whom why will would you your yours yes yeah ok okay sure please thanks thank let lets just like get got make made need needs want see look check run add fix new old more less much many still really maybe think thing things know way it its is going go one two us dont didnt doesnt isnt arent wasnt cant wont should shouldnt right well even ever every via per today currently time something anything everything using".split(
    " ",
  ),
);

/** Doc numbers in keyword order: prefix match on each stem, AND up to two terms, OR beyond that. */
function rankKeywords(index: LabIndex, query: string): number[] {
  const all = words(query);
  const useful = all.filter((t) => t.length > 1 && !STOPWORDS.has(t));
  const terms = (useful.length > 0 ? useful : all).map(porterStem);
  const scores = new Map<number, number>();
  const matched = new Map<number, number>();
  for (const term of terms) {
    const weights = new Map<number, number>();
    for (const [stem, list] of index.postings) {
      if (!stem.startsWith(term)) continue;
      for (const [doc, weight] of list) weights.set(doc, (weights.get(doc) ?? 0) + weight);
    }
    const n = weights.size;
    const idf = Math.max(1e-6, Math.log((index.docs.length - n + 0.5) / (n + 0.5)));
    for (const [doc, tf] of weights) {
      const norm = 1.2 * (0.25 + (0.75 * index.docs[doc]!.length) / index.averageLength);
      scores.set(doc, (scores.get(doc) ?? 0) + (idf * tf * 2.2) / (tf + norm));
      matched.set(doc, (matched.get(doc) ?? 0) + 1);
    }
  }
  const required = terms.length <= 2 ? terms.length : 1;
  return Array.from(scores)
    .filter(([doc]) => matched.get(doc)! >= required)
    .sort((a, b) => b[1] - a[1] || a[0] - b[0])
    .slice(0, CANDIDATES)
    .map(([doc]) => doc);
}

/** Follows superseded_by to the note that is current now, with a cycle guard. */
function liveSuccessor(index: LabIndex, doc: number): number | null {
  const seen = new Set([doc]);
  let current = doc;
  for (;;) {
    const target = index.docs[current]!.supersededBy;
    const next = target ? index.docs.findIndex((d) => d.name === target || d.path === target) : -1;
    if (next < 0 || seen.has(next)) return current === doc ? null : current;
    seen.add(next);
    current = next;
  }
}

export function searchLab(index: LabIndex, query: string, vectors = true, k = 6): LabHit[] {
  const { docs } = index;
  const keywordRanks = new Map(rankKeywords(index, query).map((doc, i) => [doc, i + 1]));
  const cosines: number[] = [];
  const vectorRanks = new Map<number, number>();
  if (vectors) {
    const q = embed(query);
    for (const doc of docs) {
      let best = -1;
      for (const vec of doc.vectors) best = Math.max(best, dot(q, vec));
      cosines.push(best);
    }
    Array.from(cosines.keys())
      .filter((doc) => cosines[doc]! >= MIN_COSINE)
      .sort((a, b) => cosines[b]! - cosines[a]!)
      .slice(0, CANDIDATES)
      .forEach((doc, i) => vectorRanks.set(doc, i + 1));
  }

  const scores = new Map<number, number>();
  const arms = new Map<number, string[]>();
  const needle = query.toLowerCase().trim();
  for (const doc of new Set([...keywordRanks.keys(), ...vectorRanks.keys()])) {
    const kw = keywordRanks.get(doc);
    const vec = vectorRanks.get(doc);
    const { title, name } = docs[doc]!;
    const exact = title.toLowerCase().includes(needle) || name.toLowerCase().includes(needle);
    scores.set(
      doc,
      (kw ? BM25_RRF_WEIGHT / (RRF_K + kw) : 0) +
        (vec ? 1 / (RRF_K + vec) : 0) +
        (needle && exact ? 0.015 : 0),
    );
    arms.set(doc, [...(kw ? ["bm25"] : []), ...(vec ? ["vec"] : [])]);
  }

  for (const doc of Array.from(scores.keys())) {
    const successor = liveSuccessor(index, doc);
    if (successor === null) continue;
    const old = scores.get(doc)!;
    if ((scores.get(successor) ?? 0) <= old) {
      scores.set(successor, old + 0.002);
      arms.set(successor, [...(arms.get(successor) ?? []), "successor"]);
    }
    scores.set(doc, old * 0.85);
  }

  return Array.from(scores)
    .sort((a, b) => b[1] - a[1])
    .slice(0, k)
    .map(([doc, score]) => {
      const successor = liveSuccessor(index, doc);
      return {
        path: docs[doc]!.path,
        title: docs[doc]!.title,
        score,
        arms: arms.get(doc) ?? [],
        keywordRank: keywordRanks.get(doc) ?? null,
        cosine: cosines[doc] ?? null,
        supersededBy: successor === null ? null : docs[successor]!.path,
      };
    });
}

// ---- benchmarks/run_bench.py: the same synthetic notes and queries ----

const TOPICS = [
  "sqlite fts5 wal hybrid indexing bm25 checkpoint",
  "kubernetes ingress envoy mtls grpc loadbalancer service-mesh",
  "postgres vacuum btree partitioning replication pgbouncer wal",
  "cloudflare workers r2 d1 wrangler kv zero-trust",
  "swift swiftui menubar actors concurrency spotlight shortcuts",
  "security gitleaks symlinks sandbox oauth passkeys audit",
  "git rebase merge-driver submodules worktrees bisect hooks",
  "onnx quantization embeddings cosine tokenizer inference bge",
].map((t) => t.split(" "));

export const BENCH_QUERIES = [
  "sqlite fts5 wal checkpoint tuning",
  "cloudflare workers d1 wrangler deployment",
  "gitleaks pre-push secret scanning symlinks",
  "swiftui menubar actors concurrency",
  "git merge-driver worktrees conflict free",
  "onnx quantized bge embeddings cosine",
  "postgres vacuum btree replication",
  "envoy mtls grpc ingress loadbalancer",
];

const pad = (n: number, width: number) => String(n).padStart(width, "0");

export function benchNote(i: number, count: number): LabNote {
  const t = TOPICS[i % TOPICS.length]!;
  const title = `Engineering Note ${pad(i, 4)} on ${t[0]![0]!.toUpperCase()}${t[0]!.slice(1)} ${t[1]!.toUpperCase()}`;
  return {
    path: `wiki/note-${pad(i, 4)}.md`,
    text:
      `---\ntitle: ${title}\ntype: wiki\nstatus: active\nupdated: 2026-12-${pad((i % 28) + 1, 2)}\n` +
      `valid_from: 2026-12-01\ntags: [${t.slice(0, 4).join(", ")}]\n` +
      `description: Operational guidance for ${t[0]} ${t[1]} and ${t[2]} in service #${i}.\n---\n\n` +
      `# ${title}\n\nDetailed architecture notes covering ${t.join(", ")}. ` +
      `When tuning ${t[0]} at scale, measure ${t[3]} and ${t[4]} latency before changing defaults. ` +
      `Cross-reference [[note-${pad((i + 1) % count, 4)}]] for rollout history.\n`,
  };
}

/** Median and p95 the way run_bench.py computes them. */
export function percentiles(samples: number[]): { p50: number; p95: number } {
  const s = samples.toSorted((a, b) => a - b);
  const mid = s.length >> 1;
  return {
    p50: s.length % 2 ? s[mid]! : (s[mid - 1]! + s[mid]!) / 2,
    p95: s[Math.min(s.length - 1, Math.floor(s.length * 0.95))]!,
  };
}

/**
 * 24 timed queries (3 passes over 8) after one untimed pass, so the JIT has compiled the search. Browsers round their clocks to as much as a
 * millisecond, so each sample is the mean of `repeats` identical searches.
 */
export function runLabBench(index: LabIndex, vectors: boolean, repeats = 8): number[] {
  for (const query of BENCH_QUERIES) searchLab(index, query, vectors, 8);
  const samples: number[] = [];
  for (let pass = 0; pass < 3; pass += 1) {
    for (const query of BENCH_QUERIES) {
      const start = performance.now();
      for (let r = 0; r < repeats; r += 1) searchLab(index, query, vectors, 8);
      samples.push((performance.now() - start) / repeats);
    }
  }
  return samples;
}
