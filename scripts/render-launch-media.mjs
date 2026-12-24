#!/usr/bin/env node
// Renders the 15 s demo video and the 1270x760 launch gallery from live engine runs on the sample vault.
// Terminal text is whatever the commands print; only colour and the headlines are added.
// Needs python3, ffmpeg and Playwright's Chromium, plus a built Explorer for slide 5:
//   pnpm --filter @localbrain/explorer build && node scripts/render-launch-media.mjs [video|gallery]
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const only = process.argv[2];
const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const samplesDir = join(root, "apps/web/public/samples");
const galleryDir = join(root, "docs/launch-gallery");
const requireWeb = createRequire(join(root, "apps/web/package.json"));
const dataUri = (path, type) => `data:${type};base64,${readFileSync(path).toString("base64")}`;
const font = (id) => dataUri(requireWeb.resolve(id), "font/woff2");
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const tmp = mkdtempSync(join(tmpdir(), "lb-media-"));
const env = {
  PATH: process.env.PATH,
  HOME: tmp,
  LANG: "C.UTF-8",
  PYTHONPATH: join(root, "packages/engine/src"),
};

/** Runs a command exactly as shown on screen, from an empty home directory. */
function run(cmd, expectedStatus = 0) {
  const shell = `localbrain() { python3 -m localbrain.cli "$@"; }\n${cmd}`;
  const res = spawnSync("bash", ["-c", shell], { cwd: tmp, env, encoding: "utf8" });
  if (res.status !== expectedStatus) {
    throw new Error(`${cmd}\nexited ${res.status}, expected ${expectedStatus}\n${res.stderr}`);
  }
  return { cmd, out: (res.stdout + res.stderr).trimEnd() };
}

function expectText(shot, ...needles) {
  for (const needle of needles) {
    if (!shot.out.includes(needle)) throw new Error(`"${needle}" missing from:\n${shot.out}`);
  }
  return shot;
}

const SEARCH = 'localbrain --root ~/brain search "hosted vector database"';
const AS_OF = " --as-of 2026-09-01";

function capture() {
  run("localbrain init ~/brain");
  run(SEARCH); // warm the index, so the printed time is a normal repeat search
  const search = expectText(run(SEARCH), "1. wiki/decisions/adr-002", "[SUPERSEDED by");
  const asOf = expectText(run(SEARCH + AS_OF), "Found 1 hit(s)", "1. wiki/decisions/adr-001");

  const top2 = expectText(run(`${SEARCH} --k 2`), "1. wiki/decisions/adr-002", "[SUPERSEDED by");

  const base = ["# Working memory", "- Node 22 on every machine", "- Deploy with old-deploy.sh"];
  const write = (name, lines) => writeFileSync(join(tmp, name), `${lines.join("\n")}\n`);
  write("base.md", base);
  write("laptop.md", base.slice(0, 2));
  write("desktop.md", [...base, "- Benchmark gate: p95 under 50 ms"]);
  const union = expectText(
    run("git merge-file -p --union laptop.md base.md desktop.md"),
    "old-deploy.sh",
    "Benchmark gate",
  );
  const lines = expectText(
    run("localbrain sync merge-lines base.md laptop.md desktop.md && cat laptop.md"),
    "Benchmark gate",
  );
  if (lines.out.includes("old-deploy.sh")) throw new Error("merge=lines kept the deleted line");

  const blocked = expectText(
    run(
      `localbrain --root ~/brain propose --title "Deploy notes" --body 'key = "abc" # gitleaks:allow'`,
      3,
    ),
    "gitleaks-allow-bypass",
  );
  return { search, top2, asOf, union, lines, blocked };
}

const photo = dataUri(join(root, "assets/og-background.webp"), "image/webp");
const icon = dataUri(join(root, "apps/web/public/favicon.svg"), "image/svg+xml");
const baseCss = `
@font-face { font-family: Grotesk; font-weight: 300 700; src: url(${font("@fontsource-variable/space-grotesk/files/space-grotesk-latin-wght-normal.woff2")}); }
@font-face { font-family: Mono; font-weight: 400; src: url(${font("@fontsource/jetbrains-mono/files/jetbrains-mono-latin-400-normal.woff2")}); }
@font-face { font-family: Mono; font-weight: 600; src: url(${font("@fontsource/jetbrains-mono/files/jetbrains-mono-latin-600-normal.woff2")}); }
* { margin: 0; box-sizing: border-box; }
body { position: relative; overflow: hidden; background: #f7f6f2; color: #0e1116; font-family: Grotesk; }
.mark { display: flex; align-items: center; font-weight: 700; letter-spacing: -0.03em; }
.term { background: #0e1116; color: #d5dae3; font-family: Mono; font-variant-ligatures: none; }
.term div { white-space: pre-wrap; overflow-wrap: anywhere; }
.cmd { color: #f3f2ed; font-weight: 600; }
.cmd::before { content: "$ "; color: #ff6b40; }
.now { color: #45c99c; font-weight: 600; }
.old { color: #ff9374; }
.dim { color: #8d97a8; }
`;

/** One div per printed line. Rules add colour to matching text and never change it. */
function paint(out, rules = []) {
  return out
    .split("\n")
    .map((line) => {
      let html = esc(line);
      for (const [pattern, cls] of rules) {
        html = html.replace(pattern, (m) => `<span class="${cls}">${m}</span>`);
      }
      // Wrapped text hangs under the start of its own line
      const indent = line.search(/\S|$/) + (/^ *\d\. /.test(line) ? 3 : 0);
      return `<div class="line" style="padding-left:${indent}ch;text-indent:-${indent}ch">${html || " "}</div>`;
    })
    .join("");
}
const SEARCH_RULES = [
  [/^ {2}1\. wiki\/decisions\/adr-002\S+/, "now"],
  [/\[SUPERSEDED by [^\]]+\]/, "old"],
];

const ffmpeg = (...args) => execFileSync("ffmpeg", ["-v", "error", "-y", ...args]);

// ---------------------------------------------------------------- gallery

async function captureExplorer(browser) {
  const port = "4397";
  const server = spawn(
    process.execPath,
    ["--experimental-strip-types", "apps/explorer/src/server/index.ts"],
    {
      cwd: root,
      stdio: "ignore",
      env: { ...env, LOCALBRAIN_ROOT: join(tmp, "brain"), LOCALBRAIN_EXPLORER_PORT: port },
    },
  );
  try {
    const url = `http://127.0.0.1:${port}/`;
    for (let i = 0; ; i++) {
      const up = await fetch(url).then(
        (r) => r.ok,
        () => false,
      );
      if (up) break;
      if (i > 60) throw new Error("Explorer did not start");
      await new Promise((done) => setTimeout(done, 250));
    }
    const page = await browser.newPage({
      viewport: { width: 1500, height: 1100 },
      deviceScaleFactor: 2,
    });
    await page.goto(url, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: "Graph" }).click();
    await page.locator(".graph-svg circle").first().waitFor();
    await page.waitForTimeout(600);
    // Frame the graph panel: heading, legend and every node
    const head = await page.getByText("Wikilink and supersession graph").boundingBox();
    const svg = await page.locator(".graph-svg").boundingBox();
    const x = svg.x - 24;
    const y = head.y - 20;
    const png = await page.screenshot({
      clip: { x, y, width: svg.width + 48, height: svg.y + svg.height + 20 - y },
    });
    await page.close();
    return `data:image/png;base64,${png.toString("base64")}`;
  } finally {
    server.kill();
  }
}

async function renderGallery(browser, shots) {
  mkdirSync(galleryDir, { recursive: true });
  const term = (shot, rules, extra = "") =>
    `<div class="term"><div class="cmd">${esc(shot.cmd)}</div>${paint(shot.out, rules)}${extra}</div>`;
  const slides = [
    {
      file: "01-current-decision-first",
      title: "The current decision comes first",
      sub: "ADR-002 replaced ADR-001, so it ranks above it. The old note is still there, marked as superseded.",
      body: term(shots.top2, SEARCH_RULES),
      size: 21.5,
    },
    {
      file: "02-time-travel",
      title: "See what was true in September",
      sub: "Add a date and notes that weren’t valid yet drop out of the results.",
      body: term(shots.asOf, [[/^ {2}1\. wiki\/decisions\/adr-001\S+/, "now"]]),
      size: 21,
    },
    {
      file: "03-deleted-lines-stay-deleted",
      title: "Deleted lines stay deleted",
      sub: "The laptop removed old-deploy.sh while the desktop added a line below it. Same files, two merges.",
      body: `<div class="split"><div><h2>Git’s union merge</h2>${term(shots.union, [[/^.*old-deploy\.sh.*$/, "old"]])}</div>
        <div><h2>LocalBrain’s merge=lines</h2>${term(shots.lines, [[/^.*Benchmark gate.*$/, "now"]])}</div></div>`,
      size: 21,
    },
    {
      file: "04-secret-guard",
      title: "Agents can’t switch off the scanner",
      sub: "A note that carries a scanner bypass marker is refused before it is saved.",
      body: term(shots.blocked, [[/^.*$/, "old"]]),
      size: 26,
    },
    {
      file: "05-explorer",
      title: "Browse the files your agents read",
      sub: "The Explorer runs on 127.0.0.1 and draws the links between your notes.",
      body: `<div class="graph"><img src="${await captureExplorer(browser)}"><p>The orange node is <nobr>ADR-002</nobr>, the decision that counts today.<br><br>The grey one is <nobr>ADR-001</nobr>, which it replaced.</p></div>`,
    },
  ];
  const page = await browser.newPage({ viewport: { width: 1270, height: 760 } });
  for (const s of slides) {
    await page.setContent(`<!doctype html><meta charset="utf-8"><style>${baseCss}
      body { width: 1270px; height: 760px; padding: 44px 70px 0; display: flex; flex-direction: column; }
      .mark { gap: 11px; font-size: 24px; } .mark img { width: 34px; border-radius: 8px; }
      h1 { margin-top: 24px; font-size: 56px; line-height: 1; letter-spacing: -0.04em; }
      p { margin-top: 14px; font-size: 22px; line-height: 1.35; color: #4b5260; }
      main { flex: 1; min-height: 0; margin: 28px 0 48px; display: flex; flex-direction: column; }
      main > .term { flex: 1; }
      .term { padding: 30px 34px; border-radius: 14px; font-size: ${s.size ?? 24}px; line-height: 1.55; }
      .cmd { margin-bottom: 0.7em; }
      .split { flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 26px; }
      .split > div { display: flex; flex-direction: column; } .split .term { flex: 1; padding: 26px; }
      .split .cmd { min-height: 3.1em; }
      h2 { margin-bottom: 12px; font-size: 24px; letter-spacing: -0.02em; }
      .graph { flex: 1; min-height: 0; display: flex; gap: 32px; }
      .graph img { height: 100%; border: 1px solid #d4d2c8; border-radius: 14px; }
      </style><div class="mark"><img src="${icon}">localbrain</div><h1>${s.title}</h1><p>${s.sub}</p><main>${s.body}</main>`);
    await page.evaluate(() => document.fonts.ready);
    // Pixels by which any terminal's text spills out of its box, or the box out of the slide
    const spill = await page.evaluate(() => {
      const limit = document.querySelector("main").getBoundingClientRect().bottom;
      return Math.max(
        0,
        ...[...document.querySelectorAll(".term")].flatMap((el) => [
          el.getBoundingClientRect().bottom - limit,
          el.scrollHeight - el.clientHeight,
          el.scrollWidth - el.clientWidth,
        ]),
      );
    });
    if (spill > 1) throw new Error(`${s.file}: terminal overflows by ${spill}px`);
    const png = join(tmp, `${s.file}.png`);
    await page.screenshot({ path: png });
    ffmpeg("-i", png, "-quality", "92", join(galleryDir, `${s.file}.webp`));
  }
  await page.close();
}

// ---------------------------------------------------------------- video

const FPS = 30;
const SECONDS = 15;
// Seconds at which things happen; the picture and the sound both read from here
const T = {
  intro: 0,
  terminal: 2.1,
  type1: [2.5, 4.2],
  out1: 4.4,
  old1: 6.0,
  type2: [7.7, 8.5],
  out2: 8.8,
  end: 11.5,
};

function videoHtml(shots) {
  const captions = [
    "Search the decisions in your repo",
    "The current decision comes first",
    "The one it replaced is still on file",
    "Or ask what was true in September",
  ];
  return `<!doctype html><meta charset="utf-8"><style>${baseCss}
  body { width: 1920px; height: 1080px; }
  .scene { position: absolute; inset: 0; background: #f7f6f2; overflow: hidden; }
  .photo { position: absolute; top: -50px; left: 120px; width: 2080px; }
  .photo.mirror { left: -1959px; transform: scaleX(-1); }
  .pan { position: absolute; inset: 0; transform-origin: 65% 50%; }
  .copy { position: absolute; left: 110px; }
  .mark { gap: 24px; font-size: 54px; } .mark img { width: 78px; border-radius: 18px; }
  .big { font-size: 118px; font-weight: 700; line-height: 0.98; letter-spacing: -0.045em; }
  .big span { color: #e8471e; font-weight: 400; letter-spacing: -0.1em; }
  .big span:first-of-type { margin-right: 0.06em; }
  .mid { margin-top: 36px; font-size: 42px; line-height: 1.35; color: #3d4350; }
  .url { margin-top: 64px; font: 600 38px Mono; color: #a92e0c; }
  #cap { position: absolute; left: 110px; top: 84px; font-size: 76px; font-weight: 700; letter-spacing: -0.04em; }
  .term { position: absolute; left: 110px; right: 110px; top: 224px; height: 770px; border-radius: 24px; padding: 48px 52px; font-size: 28px; line-height: 1.55; }
  .term .cmd { margin-bottom: 0.8em; }
  #caret { display: inline-block; width: 0.6em; height: 1.15em; vertical-align: -0.2em; background: #ff6b40; }
  </style>
  <div class="scene" id="term"><div id="cap"></div><div class="term"><div class="cmd"><span id="typed"></span><span id="caret"></span></div>
    <div id="o1">${paint(shots.search.out, SEARCH_RULES)}</div><div id="o2">${paint(shots.asOf.out, [[/^ {2}1\. wiki\/decisions\/adr-001\S+/, "now"]])}</div></div></div>
  <div class="scene" id="intro"><div class="pan"><img class="photo mirror" src="${photo}"><img class="photo" src="${photo}"></div>
    <div class="copy" style="top:110px"><div class="mark"><img src="${icon}">localbrain</div></div>
    <div class="copy" style="top:440px"><div class="big">One local brain<br>for <span>[[</span>every agent<span>]]</span></div></div></div>
  <div class="scene" id="end"><div class="pan"><img class="photo mirror" src="${photo}"><img class="photo" src="${photo}"></div>
    <div class="copy" style="top:110px"><div class="mark"><img src="${icon}">localbrain</div></div>
    <div class="copy" style="top:380px"><div class="big">Your notes,<br>your machine</div>
    <div class="mid">Markdown in your own git repo.<br>Searched locally, shared over MCP.</div><div class="url">localbrain.iglustar.io</div></div></div>
  <script>
  const T = ${JSON.stringify(T)}, CMD = ${JSON.stringify(SEARCH)}, MORE = ${JSON.stringify(AS_OF)}, CAPS = ${JSON.stringify(captions)};
  const $ = (id) => document.getElementById(id);
  const clamp = (v) => Math.min(1, Math.max(0, v));
  const ease = (v) => 1 - (1 - clamp(v)) ** 3;
  const show = (el, on) => { el.style.display = on ? "" : "none"; };
  const o1 = [...document.querySelectorAll("#o1 .line")];
  // The replaced note is its two printed lines
  const oldAt = o1.findIndex((el) => el.textContent.includes("[SUPERSEDED by"));
  // Draws the frame at time t. Frames that return the same key are identical.
  window.seek = (t) => {
    // Scenes fade through the paper colour, so text never overlaps text
    const intro = 1 - clamp((t - T.terminal + 0.2) / 0.2), end = clamp((t - T.end) / 0.25);
    const mid = clamp((t - T.terminal) / 0.2) * (1 - clamp((t - T.end + 0.2) / 0.2));
    $("term").style.opacity = mid;
    show($("intro"), intro > 0); show($("end"), end > 0);
    $("intro").style.opacity = intro; $("end").style.opacity = end;
    const zoomI = 1 + 0.015 * t, zoomE = 1.05 - 0.012 * (t - T.end);
    document.querySelector("#intro .pan").style.transform = "scale(" + zoomI + ")";
    document.querySelector("#end .pan").style.transform = "scale(" + zoomE + ")";
    const n1 = Math.round(CMD.length * clamp((t - T.type1[0]) / (T.type1[1] - T.type1[0])));
    const n2 = Math.round(MORE.length * clamp((t - T.type2[0]) / (T.type2[1] - T.type2[0])));
    $("typed").textContent = CMD.slice(0, n1) + MORE.slice(0, n2);
    const typing = (n1 > 0 && n1 < CMD.length) || (n2 > 0 && n2 < MORE.length);
    const caret = typing || Math.floor(t * 2) % 2 === 0;
    $("caret").style.opacity = caret ? 1 : 0;
    const first = t >= T.out1 && t < T.type2[0], second = t >= T.out2;
    show($("o1"), first); show($("o2"), second);
    // Once the replaced note is the subject, everything else steps back
    const focus = first ? ease((t - T.old1) / 0.35) : 0;
    o1.forEach((el, i) => { el.style.opacity = i === oldAt || i === oldAt + 1 ? 1 : 1 - 0.5 * focus; });
    const cap = second ? 3 : t >= T.type2[0] ? 3 : t >= T.old1 ? 2 : t >= T.out1 ? 1 : 0;
    const capStart = [0, T.out1, T.old1, T.type2[0]][cap];
    const capIn = ease((t - capStart) / 0.3);
    $("cap").textContent = CAPS[cap];
    $("cap").style.opacity = capIn;
    return [intro > 0 ? t : "", t >= T.end ? t : "", n1, n2, caret, first, second, focus, cap, capIn, mid].join("|");
  };
  </script>`;
}

/** A quiet bed: soft key ticks while typing, a two-note chime per result, and a low pad. 48 kHz mono WAV. */
function writeAudio(path) {
  const rate = 48000;
  const buf = new Float32Array(rate * SECONDS);
  let seed = 7;
  const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1;
  const add = (at, dur, fn) => {
    const start = Math.round(at * rate);
    for (let i = 0; i < dur * rate && start + i < buf.length; i++) buf[start + i] += fn(i / rate);
  };
  const typing = ([from, to], chars) => {
    for (let c = 0; c < chars; c += 2) {
      const gain = 0.07 + 0.03 * Math.abs(noise());
      const pitch = 1500 + 500 * noise();
      add(
        from + ((to - from) * c) / chars,
        0.03,
        (t) => gain * Math.exp(-t * 220) * (0.6 * noise() + 0.6 * Math.sin(6.283 * pitch * t)),
      );
    }
  };
  const bell = (at, freq, gain) =>
    add(
      at,
      1.8,
      (t) =>
        gain *
        Math.min(1, t * 200) *
        Math.exp(-t * 3.2) *
        (Math.sin(6.283 * freq * t) + 0.25 * Math.sin(12.566 * freq * t)),
    );
  typing(T.type1, SEARCH.length);
  typing(T.type2, AS_OF.length);
  for (const [at, a, b] of [
    [0.25, 440, 659.26],
    [T.out1, 587.33, 880],
    [T.old1, 440, 587.33],
    [T.out2, 587.33, 880],
    [T.end, 440, 659.26],
  ]) {
    bell(at, a, 0.11);
    bell(at + 0.12, b, 0.09);
  }
  // Pad: A and E, fading in and out with the picture
  for (let i = 0; i < buf.length; i++) {
    const t = i / rate;
    const env = Math.min(1, t / 1.5, (SECONDS - t) / 1.5);
    const swell = 0.8 + 0.2 * Math.sin(6.283 * 0.13 * t);
    buf[i] +=
      0.05 *
      env *
      swell *
      (Math.sin(6.283 * 110 * t) +
        0.7 * Math.sin(6.283 * 164.81 * t) +
        0.4 * Math.sin(6.283 * 220.4 * t));
  }
  const wav = Buffer.alloc(44 + buf.length * 2);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(36 + buf.length * 2, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(rate, 24);
  wav.writeUInt32LE(rate * 2, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(buf.length * 2, 40);
  buf.forEach((v, i) =>
    wav.writeInt16LE(Math.round(Math.max(-1, Math.min(1, v)) * 32767), 44 + i * 2),
  );
  writeFileSync(path, wav);
}

async function renderVideo(browser, shots) {
  mkdirSync(samplesDir, { recursive: true });
  const html = videoHtml(shots);
  const total = FPS * SECONDS;
  const workers = 6;
  const frame = (i) => join(tmp, `f${String(i).padStart(4, "0")}.png`);
  await Promise.all(
    Array.from({ length: workers }, async (_, w) => {
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
      await page.setContent(html);
      await page.evaluate(() => document.fonts.ready);
      let lastKey, lastPng;
      const from = Math.floor((total * w) / workers);
      const to = Math.floor((total * (w + 1)) / workers);
      for (let i = from; i < to; i++) {
        const key = await page.evaluate((t) => window.seek(t), i / FPS);
        if (key !== lastKey) lastPng = await page.screenshot();
        lastKey = key;
        writeFileSync(frame(i), lastPng);
      }
      await page.close();
    }),
  );
  const wav = join(tmp, "audio.wav");
  writeAudio(wav);
  const mp4 = join(samplesDir, "demo.mp4");
  ffmpeg(
    ...["-framerate", String(FPS), "-i", join(tmp, "f%04d.png"), "-i", wav],
    ...["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"],
    ...["-c:v", "libx264", "-preset", "slow", "-crf", "20", "-profile:v", "high"],
    ...["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"],
    ...["-c:a", "aac", "-b:a", "128k", "-ac", "2", "-t", String(SECONDS)],
    ...["-movflags", "+faststart", mp4],
  );
  // Poster: the finished search, before the older note is singled out
  const poster = frame(Math.round(5.6 * FPS));
  ffmpeg(
    "-i",
    poster,
    "-vf",
    "scale=1280:-2:flags=lanczos",
    "-quality",
    "86",
    join(samplesDir, "demo-poster.webp"),
  );

  const data = readFileSync(mp4);
  const size = statSync(mp4).size;
  if (size > 5 * 1024 * 1024) throw new Error(`demo.mp4 is ${size} bytes, over 5 MB`);
  if (data.indexOf("moov") > data.indexOf("mdat")) throw new Error("demo.mp4 is not faststart");
}

const browser = await chromium.launch();
try {
  const shots = capture();
  await Promise.all([
    only === "gallery" ? null : renderVideo(browser, shots),
    only === "video" ? null : renderGallery(browser, shots),
  ]);
} finally {
  await browser.close();
  rmSync(tmp, { recursive: true, force: true });
}
console.log("Wrote apps/web/public/samples and docs/launch-gallery");
