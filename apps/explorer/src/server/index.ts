import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { serve } from "@hono/node-server";
import { createExplorerApp } from "./app.ts";
import { LocalBrainBridge } from "./bridge.ts";

const here = dirname(fileURLToPath(import.meta.url));
const staticDir = resolve(here, "../../dist");
const port = Number(process.env.LOCALBRAIN_EXPLORER_PORT ?? "4317");
const host = (process.env.LOCALBRAIN_EXPLORER_HOST ?? "127.0.0.1").trim();
const loopbackHosts = new Set(["127.0.0.1", "localhost", "::1"]);

if (!loopbackHosts.has(host.toLowerCase()) && !process.env.LOCALBRAIN_EXPLORER_TOKEN) {
  console.error(
    `Refusing to bind LocalBrain Explorer to non-loopback host '${host}' without LOCALBRAIN_EXPLORER_TOKEN.`,
  );
  process.exit(2);
}

const bridge = new LocalBrainBridge();
await bridge.ensureInitialized();

const app = createExplorerApp(bridge, staticDir);

serve({ fetch: app.fetch, port, hostname: host }, (info) => {
  console.log(
    `LocalBrain Explorer API running at http://${info.address}:${info.port} (vault: ${bridge.root})`,
  );
});
