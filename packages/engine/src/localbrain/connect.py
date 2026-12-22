"""Zero-config harness connector: generates MCP configs for Claude Code, Codex, Gemini, and T3 Code."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .config import BrainConfig

HARNESSES = ("claude", "codex", "gemini", "t3")


def _resolve_mcp_command() -> tuple[str, list[str]]:
    binary = shutil.which("localbrain-mcp")
    if binary:
        return binary, []
    cli = shutil.which("localbrain")
    if cli:
        return cli, ["mcp"]
    return sys.executable, ["-m", "localbrain.mcp_server"]


def build_harness_config(cfg: BrainConfig, harness: str) -> dict:
    if harness not in HARNESSES:
        raise ValueError(f"Unsupported harness '{harness}'. Choose from: {', '.join(HARNESSES)}")
    cmd, args = _resolve_mcp_command()
    env = {"LOCALBRAIN_ROOT": str(cfg.root)}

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
    if harness == "codex":
        args_toml = ", ".join(json.dumps(a) for a in args)
        toml_block = (
            "[mcp_servers.localbrain]\n"
            f"command = {json.dumps(cmd)}\n"
            f"args = [{args_toml}]\n"
            f'env = {{ LOCALBRAIN_ROOT = {json.dumps(str(cfg.root))} }}\n'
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
        if not dry_run and spec["format"] == "json":
            target_path = Path(spec["target_file"])
            target_path.parent.mkdir(parents=True, exist_ok=True)
            current = {}
            if target_path.is_file():
                try:
                    current = json.loads(target_path.read_text(encoding="utf-8"))
                except ValueError:
                    current = {}
            current.setdefault("mcpServers", {})
            current["mcpServers"]["localbrain"] = spec["snippet"]["mcpServers"]["localbrain"]
            target_path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
            applied = True
        results.append({**spec, "dry_run": dry_run, "applied": applied})
    return results
