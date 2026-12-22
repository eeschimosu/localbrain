#!/usr/bin/env node
/**
 * Zero-config `npx localbrain` launcher.
 * Resolves the local Python 3.12+ engine (local workspace, installed `localbrain`, or `uvx`).
 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const engineSrc = resolve(here, "../../engine/src");
const args = process.argv.slice(2);

function run(cmd, cmdArgs, extraEnv = {}) {
  const res = spawnSync(cmd, cmdArgs, {
    stdio: "inherit",
    env: { ...process.env, ...extraEnv },
  });
  if (res.error && res.error.code === "ENOENT") {
    return null;
  }
  return res.status ?? 1;
}

if (existsSync(resolve(engineSrc, "localbrain/cli.py"))) {
  const pyPath = process.env.PYTHONPATH ? `${engineSrc}:${process.env.PYTHONPATH}` : engineSrc;
  const code = run("python3", ["-m", "localbrain.cli", ...args], { PYTHONPATH: pyPath });
  if (code !== null) process.exit(code);
}

const direct = run("localbrain-py", args);
if (direct !== null) process.exit(direct);

const uvx = run("uvx", ["--from", "localbrain", "localbrain", ...args]);
if (uvx !== null) process.exit(uvx);

console.error(
  "localbrain: Python 3.12+ or `uv` is required. Install Python 3.12+ or run `brew install localbrain`.",
);
process.exit(127);
