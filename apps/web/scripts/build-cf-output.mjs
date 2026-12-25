import { cpSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const here = dirname(fileURLToPath(import.meta.url));
const webDir = resolve(here, "..");
const outRoot = resolve(webDir, ".cloudflare/output/v1");
const workerDir = resolve(outRoot, "workers/default");
const bundleDir = resolve(workerDir, "bundle");
const assetsOut = resolve(workerDir, "assets");

rmSync(outRoot, { recursive: true, force: true });
mkdirSync(bundleDir, { recursive: true });

await build({
  entryPoints: [resolve(webDir, "src/worker/index.ts")],
  outfile: resolve(bundleDir, "index.js"),
  bundle: true,
  format: "esm",
  target: "es2023",
  platform: "browser",
  minify: true,
});

cpSync(resolve(webDir, "dist"), assetsOut, { recursive: true });

writeFileSync(
  resolve(outRoot, "config.json"),
  JSON.stringify({
    producer: { name: "localbrain-build", version: "0.1.0" },
    buildContext: { isPreview: false },
  }),
);

writeFileSync(
  resolve(workerDir, "worker.config.json"),
  JSON.stringify(
    {
      name: "localbrain-web",
      compatibilityDate: "2026-12-01",
      workersDev: false,
      domains: ["localbrain.iglustar.io", "localbrain.anvilwolf.com"],
      env: {
        ASSETS: { type: "assets" },
        DB: { type: "d1", name: "localbrain-waitlist" },
      },
      assets: {
        notFoundHandling: "404-page",
        runWorkerFirst: [
          "/",
          "/privacy",
          "/privacy/*",
          "/terms",
          "/terms/*",
          "/mcp",
          "/openapi.json",
          "/api/*",
          "/.well-known/*",
          "/robots.txt",
          "/sitemap.xml",
          "/llms.txt",
          "/samples/*",
        ],
      },
      manifest: {
        type: "complete",
        mainModule: "index.js",
        modules: {
          "index.js": { type: "esm" },
        },
      },
    },
    null,
    2,
  ),
);

console.log("Built Cloudflare Worker + Astro static assets into .cloudflare/output/v1");
