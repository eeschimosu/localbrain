export type HarnessId =
  | "claude"
  | "cursor"
  | "codex"
  | "antigravity"
  | "gemini"
  | "windsurf"
  | "t3";

export interface HarnessMeta {
  id: HarnessId;
  label: string;
  file: string;
}

export const HARNESSES: readonly HarnessMeta[] = [
  { id: "claude", label: "Claude Code", file: "~/.claude.json" },
  { id: "cursor", label: "Cursor", file: "~/.cursor/mcp.json" },
  { id: "codex", label: "Codex", file: "~/.codex/config.toml" },
  { id: "antigravity", label: "Antigravity", file: "~/.gemini/config/mcp_config.json" },
  { id: "gemini", label: "Gemini CLI", file: "~/.gemini/settings.json" },
  { id: "windsurf", label: "Windsurf", file: "~/.codeium/windsurf/mcp_config.json" },
  { id: "t3", label: "T3 Code", file: "~/.t3/userdata/settings.json" },
] as const;

export const DEFAULT_HTTP_URL = "http://127.0.0.1:9447/mcp";

export interface HarnessOptions {
  harness: HarnessId;
  vault: string;
  scope: "full" | "thin";
  readonly: boolean;
  transport: "stdio" | "http";
}

const BARE_SHELL_RE = /^[\w/.~+@%-]+$/;

function shellQuote(arg: string): string {
  if (BARE_SHELL_RE.test(arg)) return arg;
  return `'${arg.replace(/'/g, "'\\''")}'`;
}

export function vaultError(rawVault: string): string | null {
  const vault = rawVault.trim();
  if (!vault) return "Start with / or ~/";
  for (let i = 0; i < vault.length; i++) {
    const code = vault.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) return "Path cannot contain control characters";
  }
  if (!vault.startsWith("/") && !vault.startsWith("~/")) {
    return "Start with / or ~/";
  }
  return null;
}

export function buildHarness(o: HarnessOptions): {
  config: string;
  command: string;
  serve: string | null;
} {
  const vault = o.vault.trim();
  const cmdParts = ["localbrain", "--root", shellQuote(vault), "connect", "--harness", o.harness];
  if (o.scope === "thin") cmdParts.push("--scope", "thin");
  if (o.readonly) cmdParts.push("--readonly");
  if (o.transport === "http") cmdParts.push("--transport", "http");
  cmdParts.push("--apply");
  const command = cmdParts.join(" ");

  if (o.transport === "http") {
    const serveParts = ["localbrain", "--root", shellQuote(vault), "mcp", "--http"];
    if (o.scope === "thin") serveParts.push("--scope", "thin");
    if (o.readonly) serveParts.push("--readonly");
    const serve = serveParts.join(" ");

    if (o.harness === "codex") {
      return {
        config: `[mcp_servers.localbrain]\nurl = ${JSON.stringify(DEFAULT_HTTP_URL)}\n`,
        command,
        serve,
      };
    }

    let entry: Record<string, unknown>;
    if (o.harness === "claude") {
      entry = { type: "http", url: DEFAULT_HTTP_URL };
    } else if (o.harness === "gemini") {
      entry = { httpUrl: DEFAULT_HTTP_URL };
    } else if (o.harness === "antigravity" || o.harness === "windsurf") {
      entry = { serverUrl: DEFAULT_HTTP_URL };
    } else {
      entry = { url: DEFAULT_HTTP_URL };
    }

    return {
      config: JSON.stringify({ mcpServers: { localbrain: entry } }, null, 2),
      command,
      serve,
    };
  }

  // stdio transport
  const args: string[] = [];
  if (o.scope === "thin") args.push("--scope", "thin");
  if (o.readonly) args.push("--readonly");

  if (o.harness === "codex") {
    const argsToml = args.map((a) => JSON.stringify(a)).join(", ");
    const config =
      "[mcp_servers.localbrain]\n" +
      'command = "localbrain-mcp"\n' +
      `args = [${argsToml}]\n` +
      `env = { LOCALBRAIN_ROOT = ${JSON.stringify(vault)} }\n`;
    return { config, command, serve: null };
  }

  const baseEntry: Record<string, unknown> = {
    command: "localbrain-mcp",
    args,
    env: { LOCALBRAIN_ROOT: vault },
  };
  const entry = o.harness === "claude" ? { type: "stdio", ...baseEntry } : baseEntry;

  return {
    config: JSON.stringify({ mcpServers: { localbrain: entry } }, null, 2),
    command,
    serve: null,
  };
}
