"""Zero-config harness connector: generates MCP configs for Claude Code, Cursor, Codex, Gemini, and T3 Code."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .config import BrainConfig

HARNESSES = ("claude", "cursor", "codex", "gemini", "t3")


def _resolve_mcp_command() -> tuple[str, list[str], dict[str, str]]:
    binary = shutil.which("localbrain-mcp")
    if binary:
        return binary, [], {}
    cli = shutil.which("localbrain")
    if cli:
        return cli, ["mcp"], {}
    pkg_parent = str(Path(__file__).resolve().parents[1])
    return sys.executable, ["-m", "localbrain.mcp_server"], {"PYTHONPATH": pkg_parent}


def build_harness_config(cfg: BrainConfig, harness: str) -> dict:
    if harness not in HARNESSES:
        raise ValueError(f"Unsupported harness '{harness}'. Choose from: {', '.join(HARNESSES)}")
    cmd, args, extra_env = _resolve_mcp_command()
    env = {"LOCALBRAIN_ROOT": str(cfg.root), **extra_env}

    if harness == "claude":
        return {
            "harness": "claude",
            "target_file": str(Path.home() / ".claude.json"),
            "format": "json",
            "snippet": {
                "mcpServers": {
                    "localbrain": {
                        "type": "stdio",
                        "command": cmd,
                        "args": args,
                        "env": env,
                    }
                }
            },
        }
    if harness == "cursor":
        return {
            "harness": "cursor",
            "target_file": str(Path.home() / ".cursor" / "mcp.json"),
            "format": "json",
            "snippet": {
                "mcpServers": {
                    "localbrain": {
                        "command": cmd,
                        "args": args,
                        "env": env,
                    }
                }
            },
        }
    if harness == "codex":
        args_toml = ", ".join(json.dumps(a) for a in args)
        env_pairs = ", ".join(f"{k} = {json.dumps(v)}" for k, v in env.items())
        toml_block = (
            "[mcp_servers.localbrain]\n"
            f"command = {json.dumps(cmd)}\n"
            f"args = [{args_toml}]\n"
            f"env = {{ {env_pairs} }}\n"
        )
        return {
            "harness": "codex",
            "target_file": str(Path.home() / ".codex" / "config.toml"),
            "format": "toml",
            "snippet": toml_block,
        }
    if harness == "gemini":
        return {
            "harness": "gemini",
            "target_file": str(Path.home() / ".gemini" / "settings.json"),
            "format": "json",
            "snippet": {
                "mcpServers": {
                    "localbrain": {
                        "command": cmd,
                        "args": args,
                        "env": env,
                    }
                }
            },
        }
    # T3 Code
    return {
        "harness": "t3",
        "target_file": str(Path.home() / ".t3" / "mcp.json"),
        "format": "json",
        "snippet": {
            "mcpServers": {
                "localbrain": {
                    "transport": "stdio",
                    "command": cmd,
                    "args": args,
                    "env": env,
                }
            }
        },
    }


def connect_harnesses(cfg: BrainConfig, target: str = "all", *, dry_run: bool = True) -> list[dict]:
    selected = HARNESSES if target == "all" else (target,)
    results: list[dict] = []
    for h in selected:
        spec = build_harness_config(cfg, h)
        applied = False
        backup_file: str | None = None
        if not dry_run and spec["format"] == "json":
            target_path = Path(spec["target_file"])
            target_path.parent.mkdir(parents=True, exist_ok=True)
            current: dict = {}
            if target_path.is_file():
                raw_text = target_path.read_text(encoding="utf-8")
                try:
                    parsed = json.loads(raw_text)
                except ValueError as exc:
                    raise ValueError(
                        f"Refusing to overwrite non-standard or invalid JSON in {target_path}: {exc}. "
                        "Fix the file or merge the printed snippet manually."
                    ) from exc
                if not isinstance(parsed, dict):
                    raise ValueError(f"Refusing to overwrite non-object JSON config in {target_path}")
                current = parsed
                bak_path = target_path.with_name(target_path.name + ".bak")
                bak_path.write_text(raw_text, encoding="utf-8")
                backup_file = str(bak_path)
            current.setdefault("mcpServers", {})
            if not isinstance(current["mcpServers"], dict):
                raise ValueError(f"Refusing to overwrite non-object mcpServers key in {target_path}")
            current["mcpServers"]["localbrain"] = spec["snippet"]["mcpServers"]["localbrain"]
            target_path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
            applied = True
        entry = {**spec, "dry_run": dry_run, "applied": applied}
        if backup_file:
            entry["backup_file"] = backup_file
        results.append(entry)
    return results
