import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import engineSnapshots from "./engineSnapshots.json";
import { buildHarness, HARNESSES, type HarnessId, vaultError } from "./harnessConfig.ts";
import { citationLine } from "./vaultNotes.ts";

interface GoldenCase {
  variant: string;
  harness: HarnessId;
  scope: "full" | "thin";
  readonly: boolean;
  transport: "stdio" | "http";
  format: "json" | "toml";
  config: string;
  serve_command: string | null;
}

const goldenPath = resolve(
  import.meta.dirname,
  "../../../../packages/engine/tests/fixtures/harness_configs.json",
);
const golden = JSON.parse(readFileSync(goldenPath, "utf-8")) as {
  vault: string;
  cases: GoldenCase[];
};

describe("harnessConfig (7-harness generator + golden parity with Python engine)", () => {
  it("lists all 7 harnesses with expected target files", () => {
    expect(HARNESSES.map((h) => h.id)).toEqual([
      "claude",
      "cursor",
      "codex",
      "antigravity",
      "gemini",
      "windsurf",
      "t3",
    ]);
    const byId = Object.fromEntries(HARNESSES.map((h) => [h.id, h.file]));
    expect(byId.t3).toBe("~/.t3/userdata/settings.json");
    expect(byId.antigravity).toBe("~/.gemini/config/mcp_config.json");
    expect(byId.windsurf).toBe("~/.codeium/windsurf/mcp_config.json");
  });

  it("matches every Python golden fixture case byte-for-byte", () => {
    expect(golden.cases.length).toBe(21);
    for (const c of golden.cases) {
      const built = buildHarness({
        harness: c.harness,
        vault: golden.vault,
        scope: c.scope,
        readonly: c.readonly,
        transport: c.transport,
      });
      expect(built.config, `${c.harness} ${c.variant}`).toBe(c.config);
      expect(built.serve, `${c.harness} ${c.variant} serve`).toBe(c.serve_command);
    }
  });

  it("quotes vault paths with spaces, quotes, and tilde safely", () => {
    const bare = buildHarness({
      harness: "claude",
      vault: "~/brain",
      scope: "full",
      readonly: false,
      transport: "stdio",
    });
    expect(bare.command).toBe("localbrain --root ~/brain connect --harness claude --apply");

    const spaced = buildHarness({
      harness: "windsurf",
      vault: "~/my brain/it's here",
      scope: "thin",
      readonly: true,
      transport: "http",
    });
    expect(spaced.command).toBe(
      "localbrain --root '~/my brain/it'\\''s here' connect --harness windsurf --scope thin --readonly --transport http --apply",
    );
    expect(spaced.serve).toBe(
      "localbrain --root '~/my brain/it'\\''s here' mcp --http --scope thin --readonly",
    );
  });

  it("validates vault paths strictly", () => {
    expect(vaultError("~/brain")).toBeNull();
    expect(vaultError("/srv/brain")).toBeNull();
    expect(vaultError("")).toBe("Start with / or ~/");
    expect(vaultError("brain")).toBe("Start with / or ~/");
    expect(vaultError("~brain")).toBe("Start with / or ~/");
    expect(vaultError("~/brain\nrm -rf /")).toContain("control");
  });

  it("citationLine matches every recorded Python engine snapshot hit line", () => {
    let checked = 0;
    for (const snap of Object.values(engineSnapshots.snapshots)) {
      for (const hit of snap.hits) {
        if (hit.line !== null) {
          expect(citationLine(hit.path, snap.query), `${snap.query} -> ${hit.path}`).toBe(hit.line);
          checked++;
        }
      }
    }
    expect(checked).toBeGreaterThanOrEqual(20);
  });
});
