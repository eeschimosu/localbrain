import { existsSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test, type Page } from "playwright/test";

const WEB_URL = process.env.LOCALBRAIN_WEB_URL ?? "http://127.0.0.1:4321";
const EXPLORER_URL = process.env.LOCALBRAIN_EXPLORER_URL ?? "http://127.0.0.1:4317";
const SHOT_DIR = resolve("e2e/screenshots");

if (!existsSync(SHOT_DIR)) {
  mkdirSync(SHOT_DIR, { recursive: true });
}

const THEMES = ["light", "dark"] as const;
const themeOf = (page: Page) => page.evaluate(() => document.documentElement.dataset.theme);

function watchProblems(page: Page): string[] {
  const problems: string[] = [];
  page.on("pageerror", (err) => problems.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(msg.text());
  });
  page.on("response", (res) => {
    if (res.status() >= 400) problems.push(`${res.status()} ${res.url()}`);
  });
  return problems;
}

/** Elements that stick out past the right edge. The page clips overflow, so scrollWidth alone misses them. */
function clippedElements(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const scrolls = (el: Element | null): boolean =>
      el !== null &&
      el !== document.body &&
      el !== document.documentElement &&
      (getComputedStyle(el).overflowX !== "visible" || scrolls(el.parentElement));
    return Array.from(document.querySelectorAll("body *"))
      .filter((el) => el.getBoundingClientRect().right > window.innerWidth + 1)
      .filter((el) => !scrolls(el.parentElement))
      .map((el) => `${el.tagName.toLowerCase()}.${el.getAttribute("class") ?? ""}`);
  });
}

test.describe("LocalBrain landing page", () => {
  // The Worker answers this on the real site; the local build is served as plain files
  test.beforeEach(async ({ page }) => {
    if (process.env.LOCALBRAIN_WEB_URL) return;
    await page.route("**/api/pro", (route) => route.fulfill({ json: { sale: "closed" } }));
  });

  for (const theme of THEMES) {
    test(`${theme}: scroll checkpoints render with nothing clipped and no errors`, async ({
      page,
    }, testInfo) => {
      const problems = watchProblems(page);
      await page.goto(WEB_URL, { waitUntil: "networkidle" });
      if (theme === "dark") await page.locator("#theme-toggle").click();
      expect(await themeOf(page)).toBe(theme);

      const elapsedAt: Record<number, string> = {};
      for (const pct of [0, 25, 50, 75, 100]) {
        await page.evaluate((v) => {
          const maxY = document.documentElement.scrollHeight - window.innerHeight;
          window.scrollTo({ top: Math.round((maxY * v) / 100), behavior: "instant" });
        }, pct);
        await page.waitForTimeout(500);
        expect(await clippedElements(page), `${pct}%`).toEqual([]);
        elapsedAt[pct] = (await page.locator("#hud-elapsed").textContent()) ?? "";
        await page.screenshot({
          path: resolve(
            SHOT_DIR,
            `web-${theme}-${testInfo.project.name}-${String(pct).padStart(3, "0")}.png`,
          ),
        });
      }
      expect(elapsedAt[0]).toBe("0.00 ms");
      expect(elapsedAt[100]).toBe("7.60 ms");
      expect(problems).toEqual([]);
    });
  }

  test("light is the default even when the system prefers dark", async ({ browser }) => {
    const ctx = await browser.newContext({ colorScheme: "dark" });
    const page = await ctx.newPage();
    await page.goto(WEB_URL);
    expect(await themeOf(page)).toBe("light");
    await expect(page.locator("#theme-toggle")).toHaveAttribute("aria-pressed", "false");
    await expect(page.locator("body")).toHaveCSS("background-color", "rgb(250, 249, 245)");
    await ctx.close();
  });

  test("dark choice persists, applies before first paint, and can be undone", async ({ page }) => {
    // Record the theme at the moment <body> appears, before anything can be painted
    await page.addInitScript(() => {
      new MutationObserver((_, obs) => {
        if (!document.body) return;
        (window as unknown as { __themeAtBody?: string }).__themeAtBody =
          document.documentElement.dataset.theme;
        obs.disconnect();
      }).observe(document, { childList: true, subtree: true });
    });
    const themeAtBody = () =>
      page.evaluate(() => (window as unknown as { __themeAtBody?: string }).__themeAtBody);

    await page.goto(WEB_URL);
    expect(await themeAtBody()).toBe("light");
    await page.locator("#theme-toggle").click();
    await expect(page.locator("body")).toHaveCSS("background-color", "rgb(33, 24, 19)");

    await page.reload();
    expect(await themeAtBody()).toBe("dark");
    await expect(page.locator("#theme-toggle")).toHaveAttribute("aria-pressed", "true");

    await page.locator("#theme-toggle").click();
    await page.reload();
    expect(await themeAtBody()).toBe("light");
  });

  for (const theme of THEMES) {
    test(`${theme}: hero photograph loads for this theme only`, async ({ page }) => {
      await page.addInitScript((t) => localStorage.setItem("localbrain-theme", t), theme);
      const fetched: string[] = [];
      page.on("request", (req) => {
        if (req.url().includes("/hero-")) fetched.push(req.url());
      });
      await page.goto(WEB_URL);
      const img = page.locator(`.plate__img--${theme} img`);
      await img.scrollIntoViewIfNeeded();
      await expect
        .poll(() => img.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth))
        .toBeGreaterThan(0);
      expect(fetched.length).toBeGreaterThan(0);
      expect(fetched.filter((url) => !url.includes(`/hero-${theme}`))).toEqual([]);
    });
  }

  test("social card is a 1200x630 WebP with a PNG copy", async ({ page, request }) => {
    await page.goto(WEB_URL);
    const urls = await page
      .locator('meta[property="og:image"]')
      .evaluateAll((els) => els.map((el) => el.getAttribute("content") ?? ""));
    expect(urls.map((u) => new URL(u).pathname)).toEqual(["/og-card.webp", "/og-card.png"]);
    for (const url of urls) {
      const path = new URL(url).pathname;
      expect((await request.get(WEB_URL + path)).status()).toBe(200);
      const size = await page.evaluate(async (src) => {
        const img = new Image();
        img.src = src;
        await img.decode();
        return [img.naturalWidth, img.naturalHeight];
      }, path);
      expect(size).toEqual([1200, 630]);
    }
  });

  test("demo video waits for play and ships as a faststart MP4 with sound", async ({
    page,
    request,
  }) => {
    const problems = watchProblems(page);
    const media: string[] = [];
    page.on("request", (req) => {
      if (req.url().endsWith(".mp4")) media.push(req.url());
    });
    await page.goto(WEB_URL, { waitUntil: "networkidle" });
    const video = page.locator("#demo video");
    await video.scrollIntoViewIfNeeded();
    await expect(video).toBeVisible();
    await expect(video).toHaveAttribute("controls", "");
    expect(await video.evaluate((el: HTMLVideoElement) => el.autoplay)).toBe(false);
    expect(media).toEqual([]);

    const poster = await request.get(`${WEB_URL}${await video.getAttribute("poster")}`);
    expect(poster.headers()["content-type"]).toBe("image/webp");
    const src = await video.locator("source").getAttribute("src");
    const res = await request.get(`${WEB_URL}${src}`);
    expect(res.headers()["content-type"]).toBe("video/mp4");
    const mp4 = await res.body();
    expect(mp4.byteLength).toBeLessThan(5 * 1024 * 1024);
    expect(mp4.indexOf("moov")).toBeLessThan(mp4.indexOf("mdat"));
    expect(mp4.includes("avc1") && mp4.includes("mp4a")).toBe(true);
    expect(problems).toEqual([]);
  });

  test("search lab explains ranking and benchmarks in the tab", async ({ page }) => {
    const problems = watchProblems(page);
    await page.goto(WEB_URL, { waitUntil: "networkidle" });

    // A typo: keywords miss, vectors still find the note
    await page.locator("#lab-query").scrollIntoViewIfNeeded();
    await expect(page.locator("#lab-verdict")).toContainText("Keywords matched nothing");
    await expect(page.locator("#lab-hits li").first()).toContainText("TypeScript 7");
    await page.locator('#lab-presets button[data-lab-q="secret scanning"]').click();
    await expect(page.locator("#lab-hits li").first()).toContainText("keyword #1");

    // Markup in the query stays inert, and nonsense says so
    await page.locator("#lab-query").fill('<img src=x onerror="window.__xss=1">');
    await page.locator("#lab-query").fill("zebra xylophone");
    await expect(page.locator("#lab-verdict")).toHaveText("No match from keywords or vectors.");

    // The first run starts on its own; a size button starts another
    await page.locator("#lab-strip").scrollIntoViewIfNeeded();
    await expect(page.locator("#lab-readout")).toContainText("Indexed 100 notes");
    await page.locator('#lab-size button[data-notes="1000"]').click();
    await expect(page.locator("#lab-readout")).toContainText("Indexed 1000 notes", {
      timeout: 30_000,
    });
    await expect(page.locator('[data-strip="hybrid"] .strip__dot')).toHaveCount(24);
    await expect(page.locator('[data-strip="keywords"] .strip__dot')).toHaveCount(24);
    await expect(page.locator("#lab-compare")).toContainText("23.03 ms");
    expect(await clippedElements(page)).toEqual([]);
    expect(problems).toEqual([]);
  });

  test("playground, WebMCP tools and SEO metadata work", async ({ page }) => {
    const problems = watchProblems(page);

    await page.addInitScript(() => {
      const tools = new Map<string, { execute: (input: Record<string, unknown>) => unknown }>();
      (window as unknown as Record<string, unknown>).__webMcpTools = tools;
      Object.defineProperty(navigator, "modelContext", {
        configurable: true,
        value: {
          registerTool: (tool: {
            name: string;
            execute: (input: Record<string, unknown>) => unknown;
          }) => {
            tools.set(tool.name, tool);
          },
        },
      });
    });

    await page.goto(WEB_URL, { waitUntil: "networkidle" });
    await expect(page.locator("h1")).toContainText("One local brain");

    // Verify self-hosted fonts loaded (no Google Fonts hotlink)
    const externalFonts = await page.evaluate(() =>
      Array.from(document.querySelectorAll('link[rel="stylesheet"]'))
        .map((el) => el.getAttribute("href") ?? "")
        .filter((href) => href.includes("fonts.googleapis.com")),
    );
    expect(externalFonts).toEqual([]);

    // Verify canonical + JSON-LD SoftwareApplication ($0 MIT) + FAQPage
    const canonical = await page.locator('link[rel="canonical"]').getAttribute("href");
    expect(canonical).toBe("https://localbrain.iglustar.io/");
    const ldRaw = await page.locator('script[type="application/ld+json"]').textContent();
    expect(ldRaw).toContain('"SoftwareApplication"');
    expect(ldRaw).toContain('"FAQPage"');

    // Verify WebMCP tools register and run cleanly
    const webMcpCheck = await page.evaluate(async () => {
      const tools = (
        window as unknown as {
          __webMcpTools?: Map<string, { execute: (i: Record<string, unknown>) => unknown }>;
        }
      ).__webMcpTools;
      if (!tools) return { names: [], searchTop: "", noteTitle: "", nodeCount: 0 };
      const searchRes = (await tools.get("search_demo_vault")?.execute({
        query: "hosted vector database",
        as_of: "2026-09-01",
      })) as { hits: Array<{ path: string }> };
      const noteRes = (await tools.get("get_demo_note")?.execute({
        path: "wiki/security/secret-scanning-guard.md",
      })) as { title: string };
      const graphRes = (await tools.get("inspect_knowledge_graph")?.execute({})) as {
        nodes: unknown[];
      };
      await tools
        .get("search_demo_vault")
        ?.execute({ query: "hosted vector database", mode: "hybrid", as_of: "" });
      return {
        names: Array.from(tools.keys()),
        searchTop: searchRes?.hits?.[0]?.path ?? "",
        noteTitle: noteRes?.title ?? "",
        nodeCount: graphRes?.nodes?.length ?? 0,
      };
    });
    expect(webMcpCheck.names).toEqual([
      "search_demo_vault",
      "get_demo_note",
      "inspect_knowledge_graph",
    ]);
    expect(webMcpCheck.searchTop).toBe("wiki/decisions/adr-001-cloud-vector-db.md");
    expect(webMcpCheck.noteTitle).toBe("Pre-Push Secret Scanning Guard");
    expect(webMcpCheck.nodeCount).toBeGreaterThanOrEqual(10);

    // Interactive playground controls: engine snapshot badge, time travel, MCP JSON-RPC toggle
    await expect(page.locator("#demo-source-badge")).toContainText("Recorded from engine v0.1.0");
    await expect(page.locator("#demo-inspector .is-hit")).toContainText(
      "We retired the hosted vector database",
    );
    await expect(page.locator("#demo-results .wb-hit-title").first()).toContainText("ADR-002");

    await page.locator('#time-switcher button[data-asof="2026-09-01"]').click();
    await expect(page.locator("#demo-results .wb-hit-title").first()).toContainText("ADR-001");

    await page.locator('#time-switcher button[data-asof=""]').click();
    await page.locator('#preset-bar button[data-q="gitleaks secret"]').click();
    await expect(page.locator("#demo-results")).toContainText("Pre-Push Secret Scanning Guard");
    await expect(page.locator("#demo-inspector")).toContainText("secret-scanning-guard.md");

    // Every recorded hit opens a real note
    await page.locator('#preset-bar button[data-q="swiftui menubar"]').click();
    await expect(page.locator("#demo-inspector")).toContainText("macos-menubar-companion.md");
    await page.locator('#demo-graph g[data-node$="harness-setup.md"]').click();
    await expect(page.locator("#demo-inspector")).toContainText("harness-setup.md");

    await page.locator('#pane-switcher button[data-pane="mcp"]').click();
    await expect(page.locator("#demo-mcp")).toBeVisible();
    await expect(page.locator("#demo-mcp")).toContainText('"method": "tools/call"');

    // Unstubbed static server returns 501/404 -> graceful fallback to recorded trace
    await page.locator("#run-live-mcp").click();
    await expect(page.locator("#live-status")).toContainText("No Worker at /mcp");

    // Stubbed POST /mcp returns live status + clickable path:line badges + copy citation
    await page.route("**/mcp", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          jsonrpc: "2.0",
          id: 1,
          result: {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  mode: "hybrid",
                  elapsed_ms: 1.2,
                  hits: [
                    {
                      path: "wiki/decisions/adr-002-local-sqlite-hybrid.md",
                      line: 14,
                      title: "ADR-002: Local SQLite Hybrid Search + Git Sync",
                    },
                  ],
                }),
              },
            ],
            isError: false,
          },
        }),
      });
    });
    await page.locator('#preset-bar button[data-q="hosted vector database"]').click();
    await page.locator("#run-live-mcp").click();
    await expect(page.locator("#live-status")).toContainText("HTTP 200");
    await expect(page.locator("#live-cites button")).toContainText(
      "adr-002-local-sqlite-hybrid.md:14",
    );
    await page.locator("#live-cites button").first().click();
    await expect(page.locator("#demo-inspector .sheet__path")).toContainText(
      "wiki/decisions/adr-002-local-sqlite-hybrid.md:14",
    );
    await expect(page.locator("#copy-citation")).toBeVisible();
    await page.unroute("**/mcp");

    await page.locator('#pane-switcher button[data-pane="graph"]').click();

    // Install tabs
    await page.locator('#install-switcher button:has-text("nix")').click();
    await expect(page.locator("#install-text")).toContainText(
      "nix profile install github:eeschimosu/localbrain",
    );

    // Sync & 7-harness generator (Windsurf + HTTP + thin + read-only + XSS safety)
    await page.locator('#sync-switcher button[data-sim="secret"]').click();
    await expect(page.locator("#sync-output")).toContainText("Blocked by secret guard");

    await page.locator('#harness-switcher button[data-harness="windsurf"]').click();
    await page.locator('#harness-transport button[data-transport="http"]').click();
    await page.locator('#harness-scope button[data-scope="thin"]').click();
    await page.locator("#harness-readonly").check();
    await expect(page.locator("#harness-output")).toContainText('"serverUrl"');
    await expect(page.locator("#harness-command")).toContainText(
      "localbrain --root ~/brain connect --harness windsurf --scope thin --readonly --transport http --apply",
    );
    await expect(page.locator("#harness-serve")).toContainText(
      "localbrain --root ~/brain mcp --http --scope thin --readonly",
    );

    // XSS payload in vault path stays inert (rendered via textContent only)
    await page.locator("#harness-vault").fill('/tmp/<img src=x onerror="window.__xss=1">');
    await expect(page.locator("#harness-output")).toContainText('"serverUrl"');
    const xssFired = await page.evaluate(() =>
      Boolean((window as unknown as { __xss?: number }).__xss),
    );
    expect(xssFired).toBe(false);
    await page.locator("#harness-vault").fill("~/brain");

    // No clipped elements with Windsurf HTTP panel active
    expect(await clippedElements(page)).toEqual([]);

    // Ignore the intentional unstubbed POST /mcp 501 response from the fallback check above
    expect(problems.filter((p) => !p.includes("/mcp") && !p.includes("status of 501"))).toEqual([]);
  });
});

test.describe("LocalBrain Memory Explorer (Hono 4 + React 19)", () => {
  test("searches live SQLite vault, navigates graph, and enforces secret guard on proposals", async ({
    page,
  }, testInfo) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto(EXPLORER_URL, { waitUntil: "networkidle" });
    await expect(page.locator(".brand")).toContainText("localbrain explorer");

    await expect(page.locator(".result-btn").first()).toBeVisible();
    await expect(page.locator(".result-title").first()).toContainText("ADR-002");

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow).toBe(false);

    await page.screenshot({
      path: resolve(SHOT_DIR, `explorer-search-${testInfo.project.name}.png`),
    });

    await page.getByRole("button", { name: "Graph" }).click();
    await expect(page.locator(".graph-svg circle").first()).toBeVisible();

    await page.getByRole("button", { name: "Sync & Inbox" }).click();
    await page.locator('input[placeholder="Note title"]').fill("Secret Guard E2E Test");
    const fakeSecret = `sk-proj-${"Z9y8X7w6V5u4T3s2R1q0P9o8N7m6"}`;
    await page.locator("textarea").fill(`Leaked token ${fakeSecret}`);
    await page.getByRole("button", { name: "Scan and propose" }).click();
    await expect(page.locator(".feedback-err")).toContainText("secret guard");

    await page.getByRole("button", { name: "Health" }).click();
    await expect(page.locator("h1")).toContainText("Vault health and recall benchmark");

    expect(errors).toEqual([]);
  });
});
