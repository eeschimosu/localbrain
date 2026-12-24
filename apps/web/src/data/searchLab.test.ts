import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import {
  BENCH_QUERIES,
  benchNote,
  blake2b32,
  buildLabIndex,
  percentiles,
  porterStem,
  runLabBench,
  searchLab,
} from "./searchLab.ts";
import { VAULT_NOTES } from "./vaultNotes.ts";

interface GoldenHit {
  path: string;
  score: number;
  arms: string[];
}
interface GoldenCase {
  query: string;
  hybrid: GoldenHit[];
  bm25: GoldenHit[];
  cosine?: Record<string, number>;
}
const golden = JSON.parse(
  readFileSync(
    new URL("../../../../packages/engine/tests/fixtures/search_lab.json", import.meta.url),
    "utf8",
  ),
) as { bench_note_7_of_100: string; sample: GoldenCase[]; bench_100: GoldenCase[] };

const sample = buildLabIndex(Object.entries(VAULT_NOTES).map(([path, text]) => ({ path, text })));
const bench = buildLabIndex(Array.from({ length: 100 }, (_, i) => benchNote(i, 100)));

const compact = (hits: GoldenHit[]) =>
  hits.map(({ path, score, arms }) => ({ path, score: Number(score.toFixed(5)), arms }));

describe("In-browser search lab matches the Python engine", () => {
  it("hashes features like hashlib.blake2b(digest_size=4)", () => {
    // int.from_bytes(hashlib.blake2b(b"w:sqlite", digest_size=4).digest(), "little")
    expect(blake2b32("w:sqlite")).toBe(0xbf56d118);
  });

  it.each(golden.sample)("ranks the sample vault identically for '$query'", (c) => {
    const hits = searchLab(sample, c.query);
    expect(compact(hits)).toEqual(compact(c.hybrid));
    expect(compact(searchLab(sample, c.query, false))).toEqual(compact(c.bm25));
    for (const hit of hits) expect(hit.cosine).toBeCloseTo(c.cosine![hit.path]!, 4);
  });

  it("generates the same synthetic notes as run_bench.py", () => {
    expect(benchNote(7, 100).text).toBe(golden.bench_note_7_of_100);
    expect(BENCH_QUERIES).toEqual(golden.bench_100.map((c) => c.query));
  });

  it.each(golden.bench_100)("ranks 100 benchmark notes identically for '$query'", (c) => {
    expect(compact(searchLab(bench, c.query))).toEqual(compact(c.hybrid));
    expect(compact(searchLab(bench, c.query, false))).toEqual(compact(c.bm25));
  });

  it("stems like SQLite's porter tokenizer", () => {
    const pairs = { conflicting: "conflict", merges: "merg", databases: "databas", agreed: "agre" };
    for (const [word, stem] of Object.entries(pairs)) expect(porterStem(word)).toBe(stem);
  });

  it("survives empty, symbol-only and oversized queries", () => {
    for (const q of ["", "   ", "!!!", "x".repeat(1000), "naïve 日本語 [[link]]"]) {
      expect(() => searchLab(sample, q)).not.toThrow();
    }
    expect(searchLab(sample, "")).toEqual([]);
  });

  it("times 24 queries and summarises them like run_bench.py", () => {
    expect(runLabBench(bench, true, 1)).toHaveLength(24);
    expect(percentiles([4, 1, 3, 2])).toEqual({ p50: 2.5, p95: 4 });
  });
});
