import { defineConfig } from "astro/config";
import cspHashes from "./scripts/csp-hashes.mjs";

const siteUrl = (process.env.SITE_URL ?? "https://localbrain.iglustar.io").replace(/\/+$/, "");

export default defineConfig({
  output: "static",
  integrations: [cspHashes()],
  site: siteUrl,
  build: {
    assets: "_astro",
  },
});
