import { describe, expect, it } from "vitest";
import { runDemoSearch } from "./demoCorpus.ts";

describe("Landing page live hybrid search demo", () => {
  it("promotes ADR-002 above superseded ADR-001 in current mode", () => {
    const res = runDemoSearch("hosted vector database", { mode: "hybrid" });
    expect(res.hits.length).toBeGreaterThanOrEqual(2);
    expect(res.hits[0]?.doc.path).toBe("wiki/decisions/adr-002-local-sqlite-hybrid.md");
    const adr1 = res.hits.find((h) => h.doc.path === "wiki/decisions/adr-001-cloud-vector-db.md");
    expect(adr1?.effectiveSupersededBy).toBe("wiki/decisions/adr-002-local-sqlite-hybrid.md");
  });

  it("restores ADR-001 as canonical during --as-of time travel", () => {
    const res = runDemoSearch("hosted vector database", { mode: "hybrid", asOf: "2026-09-01" });
    expect(res.hits[0]?.doc.path).toBe("wiki/decisions/adr-001-cloud-vector-db.md");
    expect(res.hits[0]?.effectiveSupersededBy).toBeNull();
  });
});
