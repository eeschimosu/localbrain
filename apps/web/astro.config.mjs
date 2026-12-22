import { defineConfig } from "astro/config";

const siteUrl = (process.env.SITE_URL ?? "https://localbrain.iglustar.io").replace(/\/+$/, "");

export default defineConfig({
  output: "static",
  site: siteUrl,
  build: {
    assets: "_astro",
  },
});
