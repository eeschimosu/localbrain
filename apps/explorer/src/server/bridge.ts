import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const engineSrc = resolve(here, "../../../../packages/engine/src");

export interface EngineBridgeOptions {
  root?: string;
  autoInit?: boolean;
}

function defaultVaultResolution(): { root: string; allowAutoInit: boolean } {
  if (process.env.LOCALBRAIN_ROOT) {
    return { root: resolve(process.env.LOCALBRAIN_ROOT), allowAutoInit: false };
  }
  const homeBrain = resolve(homedir(), "brain");
  if (existsSync(resolve(homeBrain, "brain.toml"))) {
    return { root: homeBrain, allowAutoInit: false };
  }
  return { root: resolve(tmpdir(), "localbrain-explorer-vault"), allowAutoInit: true };
}

export class LocalBrainBridge {
  readonly root: string;
  readonly allowAutoInit: boolean;

  constructor(options?: EngineBridgeOptions) {
    if (options?.root) {
      this.root = resolve(options.root);
      this.allowAutoInit = options.autoInit ?? true;
    } else {
      const def = defaultVaultResolution();
      this.root = def.root;
      this.allowAutoInit = options?.autoInit ?? def.allowAutoInit;
    }
  }

  private env(): NodeJS.ProcessEnv {
    const pyPath = process.env.PYTHONPATH ? `${engineSrc}:${process.env.PYTHONPATH}` : engineSrc;
    return {
      ...process.env,
      PYTHONPATH: pyPath,
      LOCALBRAIN_ROOT: this.root,
    };
  }

  async ensureInitialized(): Promise<void> {
    if (existsSync(resolve(this.root, "brain.toml"))) {
      return;
    }
    if (!this.allowAutoInit) {
      throw new Error(
        `Vault at ${this.root} is not initialized (missing brain.toml). Run \`localbrain init "${this.root}"\` first.`,
      );
    }
    await this.run(["init", this.root]);
  }

  async run<T = unknown>(args: string[], stdinText?: string): Promise<T> {
    const fullArgs = ["-m", "localbrain.cli", "--root", this.root, "--json", ...args];
    return new Promise<T>((resolvePromise, rejectPromise) => {
      const child = spawn("python3", fullArgs, {
        env: this.env(),
        stdio: ["pipe", "pipe", "pipe"],
      });

      const stdoutChunks: Buffer[] = [];
      const stderrChunks: Buffer[] = [];
      let totalBytes = 0;
      const maxBytes = 8 * 1024 * 1024;

      child.stdout.on("data", (chunk: Buffer) => {
        totalBytes += chunk.length;
        if (totalBytes <= maxBytes) {
          stdoutChunks.push(chunk);
        }
      });
      child.stderr.on("data", (chunk: Buffer) => {
        stderrChunks.push(chunk);
      });
      child.on("error", (err) => {
        rejectPromise(err);
      });
      child.on("close", (code) => {
        const stdout = Buffer.concat(stdoutChunks).toString("utf-8").trim();
        const stderr = Buffer.concat(stderrChunks).toString("utf-8").trim();
        if (code === 0) {
          try {
            resolvePromise(JSON.parse(stdout) as T);
          } catch {
            rejectPromise(new Error(stderr || "Invalid JSON from localbrain engine"));
          }
          return;
        }
        if (stdout) {
          try {
            const parsed = JSON.parse(stdout) as Record<string, unknown>;
            if (parsed && parsed.ok === false && typeof parsed.error === "string") {
              rejectPromise(new Error(parsed.error));
              return;
            }
            resolvePromise(parsed as T);
            return;
          } catch {
            // Fall through to stderr error
          }
        }
        rejectPromise(new Error(stderr || `localbrain engine command failed (exit ${code ?? 1})`));
      });

      if (stdinText !== undefined) {
        child.stdin.write(stdinText);
      }
      child.stdin.end();
    });
  }
}
