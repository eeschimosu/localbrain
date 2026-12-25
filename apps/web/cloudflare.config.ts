export default {
  worker: {
    name: "localbrain-web",
    compatibilityDate: "2026-12-01",
    entrypoint: "./src/worker/index.ts",
    workersDev: false,
    domains: ["localbrain.iglustar.io", "localbrain.anvilwolf.com"],
    env: {
      ASSETS: { type: "assets" },
      // The Pro waitlist. The first deploy creates the database from its name.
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
  },
};
