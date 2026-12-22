import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
const engineSrc = resolve(here, "../../../../packages/engine/src");

export interface EngineBridgeOptions {
  root: string;
}

export class LocalBrainBridge {
  readonly root: string;

  constructor(options?: Partial<EngineBridgeOptions>) {
    this.root =
      options?.root ??
      process.env.LOCALBRAIN_ROOT ??
      resolve(tmpdir(), "localbrain-explorer-vault");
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
    await this.run(["init", this.root]);
  }

  async run<T = unknown>(args: string[]): Promise<T> {
    const fullArgs = ["-m", "localbrain.cli", "--root", this.root, "--json", ...args];
    try {
      const { stdout } = await execFileAsync("python3", fullArgs, {
        env: this.env(),
        maxBuffer: 8 * 1024 * 1024,
      });
      return JSON.parse(stdout) as T;
    } catch (error) {
      const err = error as { stdout?: string; stderr?: string; message?: string };
      if (err.stdout) {
        try {
          const parsed = JSON.parse(err.stdout) as Record<string, unknown>;
          if (parsed && parsed.ok === false && typeof parsed.error === "string") {
            throw new Error(parsed.error);
          }
          return parsed as T;
        } catch (parseOrDomainErr) {
          if (parseOrDomainErr instanceof Error && parseOrDomainErr.name !== "SyntaxError") {
            throw parseOrDomainErr;
          }
        }
      }
      throw new Error(err.stderr?.trim() || err.message || "localbrain engine command failed");
    }
  }
}
