#!/usr/bin/env node
// Renders the 1200x630 social card (WebP, plus a PNG copy) with real type over assets/og-background.webp.
// Needs Playwright's Chromium and ffmpeg: node scripts/render-og-card.mjs
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const publicDir = join(root, "apps/web/public");
const dataUri = (path, type) => `data:${type};base64,${readFileSync(path).toString("base64")}`;
const font = (name) => dataUri(join(publicDir, `fonts/${name}.woff2`), "font/woff2");

const photo = dataUri(join(root, "assets/og-background.webp"), "image/webp");

const html = `<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: Grotesk; font-weight: 200 800; src: url(${font("bricolage-var")}); }
@font-face { font-family: 'Instrument Serif'; font-style: italic; src: url(${font("instrument-serif-italic")}); }
@font-face { font-family: Mono; font-weight: 400 700; src: url(${font("jetbrains-mono-var")}); }
* { margin: 0; box-sizing: border-box; }
body { width: 1200px; height: 630px; padding: 64px 0 60px 68px; display: flex; flex-direction: column; color: #3d2e25;
  font-family: Grotesk; position: relative; overflow: hidden; }
/* The photo sits 116px right of the frame; its mirror image continues the plain paper on the left */
.photo { position: absolute; z-index: -1; top: -18px; left: 116px; width: 1200px; }
.photo--mirror { left: -1084px; transform: scaleX(-1); }
.mark { display: flex; align-items: center; gap: 16px; font-size: 36px; font-weight: 800; letter-spacing: -0.035em; }
.mark img { width: 52px; border-radius: 12px; }
h1 { margin-top: auto; font-size: 74px; line-height: 0.98; font-weight: 800; letter-spacing: -0.045em; white-space: nowrap; }
h1 em { font: italic 400 1.12em/0.8 'Instrument Serif'; letter-spacing: -0.02em; }
h1 span { color: #d97757; font-weight: 400; letter-spacing: -0.1em; }
h1 span:first-of-type { margin-right: 0.06em; }
p { margin-top: 26px; font-size: 28px; line-height: 1.35; color: #5e4c40; }
.url { margin-top: auto; font: 600 23px Mono; color: #a8482a; }
</style>
<img class="photo photo--mirror" src="${photo}"><img class="photo" src="${photo}">
<div class="mark"><img src="${dataUri(join(publicDir, "favicon.svg"), "image/svg+xml")}">localbrain</div>
<h1>One local brain<br>for <span>[[</span><em>every agent</em><span>]]</span></h1>
<p>Markdown in your own git repo.<br>Searched locally, shared over MCP.</p>
<div class="url">localbrain.iglustar.io</div>`;

const tmp = mkdtempSync(join(tmpdir(), "lb-og-"));
const shot = join(tmp, "og.png");
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  await page.setContent(html);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: shot });
  const ffmpeg = (...args) => execFileSync("ffmpeg", ["-v", "error", "-y", "-i", shot, ...args]);
  ffmpeg("-quality", "88", join(publicDir, "og-card.webp"));
  ffmpeg("-vf", "split[a][b];[a]palettegen[p];[b][p]paletteuse", join(publicDir, "og-card.png"));
} finally {
  await browser.close();
  rmSync(tmp, { recursive: true });
}
console.log("Wrote og-card.webp and og-card.png");
