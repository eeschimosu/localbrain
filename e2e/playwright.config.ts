import { defineConfig } from "playwright/test";

export default defineConfig({
  testDir: ".",
  timeout: 45_000,
  retries: 0,
  fullyParallel: true,
  use: {
    headless: true,
    trace: "off",
    ...(process.env.PLAYWRIGHT_EXECUTABLE_PATH
      ? { launchOptions: { executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH } }
      : {}),
  },
  // Local builds are served here; pass LOCALBRAIN_WEB_URL to test a deployed site instead
  webServer: process.env.LOCALBRAIN_WEB_URL
    ? undefined
    : [
        {
          command: "python3 -m http.server 4321 --bind 127.0.0.1 --directory apps/web/dist",
          cwd: "..",
          url: "http://127.0.0.1:4321/",
          reuseExistingServer: !process.env.CI,
        },
        {
          // init keeps an existing vault, so this is safe to repeat and works on a clean checkout
          command:
            "PYTHONPATH=packages/engine/src python3 -m localbrain.cli init .cache/e2e-vault && node --experimental-strip-types apps/explorer/src/server/index.ts",
          cwd: "..",
          url: "http://127.0.0.1:4317/",
          env: { LOCALBRAIN_ROOT: ".cache/e2e-vault" },
          reuseExistingServer: !process.env.CI,
        },
      ],
  projects: [
    {
      name: "desktop",
      use: { viewport: { width: 1440, height: 900 } },
    },
    {
      name: "mobile",
      use: { viewport: { width: 390, height: 844 } },
    },
  ],
});
