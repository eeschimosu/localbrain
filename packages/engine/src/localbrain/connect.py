"""Zero-config harness connector: generates and applies MCP configs for 7 AI coding harnesses."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Any

from .config import BrainConfig

HARNESSES = ("claude", "cursor", "codex", "gemini", "antigravity", "windsurf", "t3")
VALID_SCOPES = ("full", "thin")
VALID_TRANSPORTS = ("stdio", "http")
DEFAULT_HTTP_URL = "http://127.0.0.1:9447/mcp"

CODEX_BLOCK_RE = re.compile(
    r"(?m)^\[mcp_servers\.localbrain\][^\n]*\n(?:(?![ \t]*(?:[\[#]|\n|\Z))[^\n]*(?:\n|\Z))*"
)


def _resolve_mcp_command() -> tuple[str, list[str], dict[str, str]]:
    binary = shutil.which("localbrain-mcp")
    if binary:
        return binary, [], {}
    cli = shutil.which("localbrain")
    if cli:
        return cli, ["mcp"], {}
    pkg_parent = str(Path(__file__).resolve().parents[1])
    return sys.executable, ["-m", "localbrain.mcp_server"], {"PYTHONPATH": pkg_parent}


def _build_serve_command(root: Path, *, scope: str, readonly: bool) -> str:
    parts = ["localbrain", "--root", str(root), "mcp", "--http"]
    if scope == "thin":
        parts.extend(["--scope", "thin"])
    if readonly:
        parts.append("--readonly")
    return shlex.join(parts)


def _target_path(harness: str) -> Path:
    home = Path.home()
    mapping = {
        "claude": home / ".claude.json",
        "cursor": home / ".cursor" / "mcp.json",
        "codex": home / ".codex" / "config.toml",
        "gemini": home / ".gemini" / "settings.json",
        "antigravity": home / ".gemini" / "config" / "mcp_config.json",
        "windsurf": home / ".codeium" / "windsurf" / "mcp_config.json",
        "t3": home / ".t3" / "userdata" / "settings.json",
    }
    return mapping[harness]


def build_harness_config(
    cfg: BrainConfig,
    harness: str,
    *,
    scope: str = "full",
    readonly: bool = False,
    transport: str = "stdio",
) -> dict[str, Any]:
    if harness not in HARNESSES:
        raise ValueError(f"Unsupported harness '{harness}'. Choose from: {', '.join(HARNESSES)}")
    if scope not in VALID_SCOPES:
        raise ValueError(f"Unsupported scope '{scope}'. Choose from: {', '.join(VALID_SCOPES)}")
    if transport not in VALID_TRANSPORTS:
        raise ValueError(f"Unsupported transport '{transport}'. Choose from: {', '.join(VALID_TRANSPORTS)}")

    target_file = str(_target_path(harness))
    serve_cmd = _build_serve_command(cfg.root, scope=scope, readonly=readonly) if transport == "http" else None

    if transport == "http":
        if harness == "codex":
            toml_block = f"[mcp_servers.localbrain]\nurl = {json.dumps(DEFAULT_HTTP_URL)}\n"
            return {
                "harness": "codex",
                "target_file": target_file,
                "format": "toml",
                "transport": transport,
                "scope": scope,
                "readonly": readonly,
                "serve_command": serve_cmd,
                "snippet": toml_block,
            }
        if harness == "claude":
            entry: dict[str, Any] = {"type": "http", "url": DEFAULT_HTTP_URL}
        elif harness == "gemini":
            entry = {"httpUrl": DEFAULT_HTTP_URL}
        elif harness in ("antigravity", "windsurf"):
            entry = {"serverUrl": DEFAULT_HTTP_URL}
        else:
            # cursor, t3
            entry = {"url": DEFAULT_HTTP_URL}
        return {
            "harness": harness,
            "target_file": target_file,
            "format": "json",
            "transport": transport,
            "scope": scope,
            "readonly": readonly,
            "serve_command": serve_cmd,
            "snippet": {"mcpServers": {"localbrain": entry}},
        }

    # stdio transport
    cmd, base_args, extra_env = _resolve_mcp_command()
    args = list(base_args)
    if scope == "thin":
        args.extend(["--scope", "thin"])
    if readonly:
        args.append("--readonly")
    env = {"LOCALBRAIN_ROOT": str(cfg.root), **extra_env}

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
            "target_file": target_file,
            "format": "toml",
            "transport": transport,
            "scope": scope,
            "readonly": readonly,
            "snippet": toml_block,
        }

    entry = {"command": cmd, "args": args, "env": env}
    if harness == "claude":
        entry = {"type": "stdio", **entry}

    return {
        "harness": harness,
        "target_file": target_file,
        "format": "json",
        "transport": transport,
        "scope": scope,
        "readonly": readonly,
        "snippet": {"mcpServers": {"localbrain": entry}},
    }


def _merge_codex_toml(raw_text: str, new_block: str, target_path: Path) -> str:
    try:
        old_data = tomllib.loads(raw_text) if raw_text.strip() else {}
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Refusing to overwrite invalid TOML in {target_path}: {exc}") from exc

    expected_entry = tomllib.loads(new_block)["mcp_servers"]["localbrain"]
    matches = list(CODEX_BLOCK_RE.finditer(raw_text))
    if len(matches) > 1:
        raise ValueError(
            f"Refusing to modify {target_path}: multiple [mcp_servers.localbrain] blocks found."
        )
    if len(matches) == 1:
        m = matches[0]
        replacement = new_block if m.group(0).endswith("\n") else new_block.rstrip("\n")
        merged = raw_text[: m.start()] + replacement + raw_text[m.end() :]
    else:
        if raw_text and not raw_text.endswith("\n"):
            merged = raw_text + "\n\n" + new_block
        elif raw_text.strip():
            sep = "" if raw_text.endswith("\n\n") else "\n"
            merged = raw_text + sep + new_block
        else:
            merged = new_block

    try:
        new_data = tomllib.loads(merged)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(
            f"Refusing to overwrite {target_path}: merged TOML could not be verified ({exc})."
        ) from exc

    # Verify ONLY mcp_servers.localbrain changed (catches inline tables, sub-tables, or leftover keys)
    expected_full = json.loads(json.dumps(old_data))
    mcp_sec = expected_full.get("mcp_servers")
    if mcp_sec is not None and not isinstance(mcp_sec, dict):
        raise ValueError(f"Refusing to overwrite {target_path}: mcp_servers is not a table.")
    expected_full.setdefault("mcp_servers", {})
    expected_full["mcp_servers"]["localbrain"] = expected_entry

    if new_data != expected_full:
        raise ValueError(
            f"Refusing to overwrite {target_path}: existing [mcp_servers.localbrain] uses an unsupported "
            "TOML form (inline table or sub-table). Merge the printed block manually."
        )
    return merged


def _prepare_json_write(target_path: Path, entry: dict[str, Any]) -> tuple[str, bool]:
    current: dict[str, Any] = {}
    had_existing = target_path.is_file()
    if had_existing:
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
    current.setdefault("mcpServers", {})
    if not isinstance(current["mcpServers"], dict):
        raise ValueError(f"Refusing to overwrite non-object mcpServers key in {target_path}")
    current["mcpServers"]["localbrain"] = entry
    return json.dumps(current, indent=2) + "\n", had_existing


def connect_harnesses(
    cfg: BrainConfig,
    target: str = "all",
    *,
    dry_run: bool = True,
    scope: str = "full",
    readonly: bool = False,
    transport: str = "stdio",
) -> list[dict[str, Any]]:
    selected = HARNESSES if target == "all" else (target,)
    specs = [
        build_harness_config(cfg, h, scope=scope, readonly=readonly, transport=transport)
        for h in selected
    ]
    if dry_run:
        return [{**spec, "dry_run": True, "applied": False} for spec in specs]

    # Pass 1: validate and compute every merged file in memory before touching disk
    planned: list[tuple[dict[str, Any], Path, str, bool]] = []
    for spec in specs:
        target_path = Path(spec["target_file"])
        if spec["format"] == "json":
            new_text, had_existing = _prepare_json_write(
                target_path, spec["snippet"]["mcpServers"]["localbrain"]
            )
            planned.append((spec, target_path, new_text, had_existing))
        elif spec["format"] == "toml":
            had_existing = target_path.is_file()
            raw_text = target_path.read_text(encoding="utf-8") if had_existing else ""
            new_text = _merge_codex_toml(raw_text, str(spec["snippet"]), target_path)
            planned.append((spec, target_path, new_text, had_existing))

    # Pass 2: write backups (preserving permissions via copy2) and updated files
    results: list[dict[str, Any]] = []
    for spec, target_path, new_text, had_existing in planned:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        backup_file: str | None = None
        if had_existing:
            bak_path = target_path.with_name(target_path.name + ".bak")
            shutil.copy2(target_path, bak_path)
            backup_file = str(bak_path)
        target_path.write_text(new_text, encoding="utf-8")
        entry = {**spec, "dry_run": False, "applied": True}
        if backup_file:
            entry["backup_file"] = backup_file
        results.append(entry)
    return results
