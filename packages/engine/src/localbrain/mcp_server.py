"""Zero-dependency JSON-RPC 2.0 MCP server (stdio + Streamable HTTP) with strict symlink confinement and secret guard."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import socket
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import DATA_BOUNDARY_NOTE, __version__
from .config import BrainConfig, load_config
from .health import check_health
from .index import get_graph, get_links, index_stats, search_brain
from .leases import lease_task, list_tasks
from .secrets import scan_text

PROTOCOL_VERSION = "2024-11-05"
MAX_READ_BYTES = 200 * 1024
MAX_HTTP_BODY_BYTES = 1024 * 1024  # 1 MiB
MAX_QUERY_CHARS = 2000
VALID_KINDS = ("fact", "decision", "correction", "preference", "task", "note")
SLUG_SANITIZE_RE = re.compile(r"[^a-z0-9]+")
HARNESS_SANITIZE_RE = re.compile(r"[^A-Za-z0-9._ -]+")
DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINES_RANGE_RE = re.compile(r"^\d+(?:-\d*)?$")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class SecurityError(PermissionError):
    """Raised when a path escapes the brain root or hits a forbidden scope."""


class InvalidParamsError(ValueError):
    """Raised when MCP JSON-RPC parameters fail schema validation (-32602)."""


class ResourceNotFoundError(FileNotFoundError):
    """Raised when an MCP resource URI does not exist (-32002)."""


def _norm_segment(seg: str) -> str:
    return unicodedata.normalize("NFC", seg.strip().strip("/")).casefold()


def _is_thin_hidden(segment: str, hidden_dirs: tuple[str, ...]) -> bool:
    if not segment or not hidden_dirs:
        return False
    norm_hidden = {_norm_segment(h) for h in hidden_dirs if h}
    return _norm_segment(segment) in norm_hidden


def _sanitize_ident(raw: str, fallback: str = "mcp") -> str:
    cleaned = HARNESS_SANITIZE_RE.sub("", raw.replace("\r", " ").replace("\n", " ")).strip()[:40]
    return cleaned or fallback


def confine_path(cfg: BrainConfig, rel_path: str, *, scope: str = "full") -> Path:
    """Resolve and strictly confine a relative path inside cfg.root, blocking symlinks and hidden dirs."""
    cleaned = rel_path.replace("\\", "/").strip().lstrip("/")
    if not cleaned or cleaned in (".", "./"):
        return cfg.root.resolve()
    parts = [p for p in cleaned.split("/") if p]
    if any(p in ("..", ".") for p in parts):
        raise SecurityError("Path traversal ('..') is forbidden")
    if any(p.startswith(".") for p in parts):
        raise SecurityError("Dot-prefixed paths (.git, .env, etc.) are forbidden")
    if scope == "thin" and _is_thin_hidden(parts[0], cfg.hidden_thin_dirs):
        raise SecurityError(f"Directory '{parts[0]}' is hidden in thin scope")

    root_real = cfg.root.resolve()
    candidate = (root_real / cleaned).resolve()
    try:
        rel_resolved = candidate.relative_to(root_real)
    except ValueError as exc:
        raise SecurityError("Resolved path escapes brain root (symlink escape blocked)") from exc

    resolved_parts = rel_resolved.parts
    if any(p.startswith(".") for p in resolved_parts):
        raise SecurityError("Resolved path targets hidden dot-directory")
    if scope == "thin" and resolved_parts and _is_thin_hidden(resolved_parts[0], cfg.hidden_thin_dirs):
        raise SecurityError("Resolved path targets thin-hidden directory")
    return candidate


def read_brain_path(cfg: BrainConfig, rel_path: str, *, lines: str | None = None, scope: str = "full") -> dict:
    target = confine_path(cfg, rel_path, scope=scope)
    if not target.exists():
        raise FileNotFoundError(f"Not found: {rel_path}")
    if target.is_dir():
        entries: list[dict] = []
        for child in sorted(target.iterdir()):
            if child.name.startswith(".") or child.is_symlink():
                continue
            if scope == "thin" and _is_thin_hidden(child.name, cfg.hidden_thin_dirs):
                continue
            entries.append(
                {
                    "name": child.name,
                    "path": child.relative_to(cfg.root.resolve()).as_posix(),
                    "type": "dir" if child.is_dir() else "file",
                }
            )
        return {"path": rel_path, "type": "dir", "entries": entries, "note": DATA_BOUNDARY_NOTE}

    raw = target.read_bytes()
    truncated = len(raw) > MAX_READ_BYTES
    text = raw[:MAX_READ_BYTES].decode("utf-8", errors="replace")
    all_lines = text.splitlines()
    start_line = 1
    end_line = len(all_lines)
    if lines:
        if "-" in lines:
            a, _, b = lines.partition("-")
            start_line = max(1, int(a)) if a.strip().isdigit() else 1
            end_line = min(len(all_lines), int(b)) if b.strip().isdigit() else len(all_lines)
        elif lines.strip().isdigit():
            start_line = max(1, int(lines.strip()))
            end_line = min(len(all_lines), start_line)
    slice_lines = all_lines[start_line - 1 : end_line]
    return {
        "path": target.relative_to(cfg.root.resolve()).as_posix(),
        "type": "file",
        "start_line": start_line,
        "end_line": end_line,
        "total_lines": len(all_lines),
        "truncated": truncated,
        "content": "\n".join(slice_lines),
        "note": DATA_BOUNDARY_NOTE,
    }


def propose_knowledge(
    cfg: BrainConfig,
    *,
    title: str,
    body: str,
    kind: str = "note",
    links: list[str] | None = None,
    caller: str = "mcp",
    harness: str = "unknown",
) -> dict:
    if kind not in VALID_KINDS:
        raise ValueError(f"Invalid kind '{kind}'. Must be one of: {', '.join(VALID_KINDS)}")
    clean_title = title.replace("\r", " ").replace("\n", " ").strip()
    if not clean_title or not body.strip():
        raise ValueError("title and body are required")

    now = datetime.now(timezone.utc)
    date_prefix = now.strftime("%Y-%m-%d")
    slug = SLUG_SANITIZE_RE.sub("-", clean_title.lower()).strip("-")[:60] or "proposal"
    host = _sanitize_ident(socket.gethostname().split(".")[0].lower(), "host")
    safe_caller = _sanitize_ident(caller, "mcp")
    safe_harness = _sanitize_ident(harness, "unknown")
    safe_links = [
        json.dumps(str(item).replace("\r", " ").replace("\n", " ").strip())
        for item in (links or [])
        if str(item).strip()
    ]
    links_str = ", ".join(safe_links)

    doc_text = (
        "---\n"
        f"title: {json.dumps(clean_title)}\n"
        f"type: {kind}\n"
        "status: proposed\n"
        f"updated: {date_prefix}\n"
        f"valid_from: {date_prefix}\n"
        f"provenance: {safe_caller}@{safe_harness}/{host} ({now.strftime('%Y-%m-%dT%H:%M:%SZ')})\n"
        + (f"links: [{links_str}]\n" if links_str else "")
        + "---\n\n"
        f"# {clean_title}\n\n"
        f"{body.strip()}\n"
    )

    findings = scan_text(doc_text, path=f"inbox/{date_prefix}-{slug}.md", gitleaks_bin=cfg.gitleaks_bin)
    if findings:
        raise SecurityError(
            f"Proposal blocked by secret guard ({len(findings)} finding(s): "
            + ", ".join(f"{f.rule}@L{f.line}" for f in findings)
            + ")"
        )

    inbox = confine_path(cfg, "inbox", scope="full")
    inbox.mkdir(parents=True, exist_ok=True)
    # Re-confine after mkdir in case inbox was a symlink
    inbox = confine_path(cfg, "inbox", scope="full")

    # Atomic exclusive file creation prevents concurrent proposals from colliding
    suffix = 1
    while True:
        filename = f"{date_prefix}-{slug}.md" if suffix == 1 else f"{date_prefix}-{slug}-{suffix}.md"
        target = inbox / filename
        try:
            with target.open("x", encoding="utf-8") as fh:
                fh.write(doc_text)
            break
        except FileExistsError:
            suffix += 1
            if suffix > 10000:
                raise RuntimeError("Too many concurrent proposals with the same title")

    return {
        "ok": True,
        "path": target.relative_to(cfg.root.resolve()).as_posix(),
        "status": "proposed",
        "note": "Saved to inbox/ for human review before promotion into wiki/ or memory/.",
    }


def recent_changes(
    cfg: BrainConfig,
    *,
    scope: str | None = None,
    limit: int = 12,
    exclude_prefixes: tuple[str, ...] | None = None,
) -> list[dict]:
    root_real = cfg.root.resolve()
    norm_excluded = {_norm_segment(p) for p in (exclude_prefixes or ()) if p}

    def _hidden(rel: str) -> bool:
        if not norm_excluded:
            return False
        first = _norm_segment(rel.split("/", 1)[0])
        return first in norm_excluded

    def _safe_file(full: Path) -> bool:
        if full.is_symlink():
            return False
        try:
            full.resolve().relative_to(root_real)
            return full.is_file()
        except (OSError, ValueError):
            return False

    items: list[dict] = []
    seen: set[str] = set()
    if (cfg.root / ".git").exists():
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(cfg.root),
                "-c",
                "core.quotePath=false",
                "log",
                f"-n{limit * 3}",
                "--name-only",
                "--pretty=format:__COMMIT__|%cI|%s",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        cur_date = ""
        cur_msg = ""
        for line in proc.stdout.splitlines():
            if line.startswith("__COMMIT__|"):
                _, cur_date, cur_msg = line.split("|", 2)
                continue
            p = line.strip()
            if not p or not p.endswith(".md") or p in seen or _hidden(p):
                continue
            if scope and not p.startswith(scope.rstrip("/") + "/"):
                continue
            if _safe_file(cfg.root / p):
                seen.add(p)
                items.append({"path": p, "updated_at": cur_date, "commit": cur_msg})
                if len(items) >= limit:
                    return items

    # Fallback to mtime walk (skip symlinks, deduplicate against git results, ignore broken files)
    candidates: list[tuple[float, str]] = []
    for dirpath, dirnames, filenames in os.walk(cfg.root, followlinks=False):
        dirnames[:] = [
            d for d in sorted(dirnames) if not d.startswith(".") and not (Path(dirpath) / d).is_symlink()
        ]
        for fname in filenames:
            if not fname.lower().endswith(".md"):
                continue
            full = Path(dirpath) / fname
            if not _safe_file(full):
                continue
            rel = full.relative_to(cfg.root).as_posix()
            if rel in seen or _hidden(rel):
                continue
            if scope and not rel.startswith(scope.rstrip("/") + "/"):
                continue
            try:
                mtime = full.stat().st_mtime
            except OSError:
                continue
            candidates.append((mtime, rel))

    candidates.sort(key=lambda item: item[0], reverse=True)
    for mtime, rel in candidates:
        ts = datetime.fromtimestamp(mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        items.append({"path": rel, "updated_at": ts, "commit": ""})
        seen.add(rel)
        if len(items) >= limit:
            break
    return items


def _require_str(args: dict[str, Any], key: str, *, allow_empty: bool = False, max_len: int | None = None) -> str:
    if key not in args:
        raise InvalidParamsError(f"Missing required parameter: '{key}'")
    val = args[key]
    if not isinstance(val, str):
        raise InvalidParamsError(f"Parameter '{key}' must be a string")
    if not allow_empty and not val.strip():
        raise InvalidParamsError(f"Parameter '{key}' must not be empty")
    if max_len is not None and len(val) > max_len:
        raise InvalidParamsError(f"Parameter '{key}' exceeds maximum length ({max_len})")
    return val


def _optional_str(args: dict[str, Any], key: str, *, max_len: int | None = None) -> str | None:
    if key not in args or args[key] is None:
        return None
    val = args[key]
    if not isinstance(val, str):
        raise InvalidParamsError(f"Parameter '{key}' must be a string")
    if max_len is not None and len(val) > max_len:
        raise InvalidParamsError(f"Parameter '{key}' exceeds maximum length ({max_len})")
    return val


def _optional_int(args: dict[str, Any], key: str, default: int, *, minimum: int, maximum: int) -> int:
    if key not in args or args[key] is None:
        return default
    val = args[key]
    if isinstance(val, bool) or not isinstance(val, int):
        raise InvalidParamsError(f"Parameter '{key}' must be an integer")
    if val < minimum or val > maximum:
        raise InvalidParamsError(f"Parameter '{key}' must be between {minimum} and {maximum}")
    return val


def _optional_bool(args: dict[str, Any], key: str, default: bool = False) -> bool:
    if key not in args or args[key] is None:
        return default
    val = args[key]
    if not isinstance(val, bool):
        raise InvalidParamsError(f"Parameter '{key}' must be a boolean")
    return val


class LocalBrainMCPServer:
    def __init__(self, cfg: BrainConfig, *, scope: str = "full", readonly: bool = False, harness: str = "mcp") -> None:
        self.cfg = cfg
        self.scope = scope
        self.readonly = readonly
        self.harness = _sanitize_ident(harness, "mcp")

    def tool_definitions(self) -> list[dict]:
        all_tools: list[dict] = [
            {
                "name": "search",
                "description": (
                    "Hybrid SQLite FTS5 + vector search over the local brain (supersession-aware). "
                    "Returns pointers (path, line, title, score, arms, superseded_by); use `get` to read full pages."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query or quoted phrase"},
                        "k": {"type": "integer", "minimum": 1, "maximum": 25, "default": 8},
                        "scope": {"type": "string", "description": "Comma-separated scopes: wiki,memory,tasks,gaps"},
                        "as_of": {"type": "string", "description": "Optional YYYY-MM-DD date for time-travel supersession"},
                        "no_vectors": {"type": "boolean", "default": False},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "get",
                "description": "Read a brain file or list a directory by relative path. Strictly confined inside brain root.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path relative to brain root"},
                        "lines": {"type": "string", "description": "Optional line range e.g. '1-40' or '20-'"},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "links",
                "description": "Inspect incoming and outgoing [[wikilinks]] for a page.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "page": {"type": "string"},
                        "direction": {"type": "string", "enum": ["both", "in", "out"], "default": "both"},
                    },
                    "required": ["page"],
                },
            },
            {
                "name": "recent",
                "description": "List recently updated notes from git history or mtimes.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "scope": {"type": "string"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 12},
                    },
                },
            },
            {
                "name": "where",
                "description": "Summarize where work stands on a topic across matching notes and active tasks.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "topic": {"type": "string"},
                    },
                    "required": ["topic"],
                },
            },
            {
                "name": "task_list",
                "description": "List active tasks in memory/tasks/ with owner and lease expiry.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "status": {"type": "string", "description": "open, blocked, done, or all"},
                    },
                },
            },
            {
                "name": "task_lease",
                "description": "Acquire, renew, or release an atomic TTL lease on memory/tasks/<slug>.md.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "slug": {"type": "string"},
                        "owner": {"type": "string"},
                        "release": {"type": "boolean", "default": False},
                    },
                    "required": ["slug", "owner"],
                },
            },
            {
                "name": "propose",
                "description": "Propose new knowledge into inbox/ with provenance after mandatory secret scanning.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "body": {"type": "string"},
                        "kind": {"type": "string", "enum": list(VALID_KINDS), "default": "note"},
                        "links": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["title", "body"],
                },
            },
            {
                "name": "health",
                "description": "Inspect index health, vector coverage, unresolved links, git sync, and secret guard status.",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]

        filtered: list[dict] = []
        for tool in all_tools:
            name = tool["name"]
            if self.readonly and name in ("task_lease", "propose"):
                continue
            if self.scope == "thin" and name == "task_lease":
                continue
            filtered.append(tool)
        return filtered

    def call_tool(self, name: str, args: dict[str, Any]) -> dict:
        if not isinstance(args, dict):
            raise InvalidParamsError("Tool arguments must be a JSON object")

        allowed = {t["name"] for t in self.tool_definitions()}
        known_all = {"search", "get", "links", "recent", "where", "task_list", "task_lease", "propose", "health"}
        if name not in known_all:
            raise InvalidParamsError(f"Unknown tool: {name}")
        if name not in allowed:
            raise PermissionError(f"Tool '{name}' is not enabled in scope={self.scope}, readonly={self.readonly}")

        thin_excluded = self.cfg.hidden_thin_dirs if self.scope == "thin" else None

        if name == "search":
            query = _require_str(args, "query", max_len=MAX_QUERY_CHARS)
            k = _optional_int(args, "k", 8, minimum=1, maximum=25)
            scope_arg = _optional_str(args, "scope", max_len=200)
            scopes = [s.strip() for s in scope_arg.split(",") if s.strip()] if scope_arg else None
            as_of = _optional_str(args, "as_of", max_len=32)
            if as_of is not None and as_of != "" and not DATE_ISO_RE.match(as_of):
                raise InvalidParamsError("Parameter 'as_of' must match YYYY-MM-DD")
            as_of = as_of or None
            no_vectors = _optional_bool(args, "no_vectors", False)
            include_proposed = _optional_bool(args, "include_proposed", False)
            hits, ms = search_brain(
                self.cfg,
                query,
                k=k,
                scopes=scopes,
                as_of=as_of,
                use_vectors=not no_vectors,
                exclude_prefixes=thin_excluded,
                include_proposed=include_proposed,
            )
            return {"hits": [h.to_dict() for h in hits], "elapsed_ms": ms, "note": DATA_BOUNDARY_NOTE}

        if name == "get":
            path_arg = _require_str(args, "path", allow_empty=True, max_len=512)
            lines = _optional_str(args, "lines", max_len=32)
            if lines is not None and lines != "" and not LINES_RANGE_RE.match(lines):
                raise InvalidParamsError("Parameter 'lines' must match '<start>' or '<start>-<end>'")
            return read_brain_path(self.cfg, path_arg, lines=lines or None, scope=self.scope)

        if name == "links":
            page = _require_str(args, "page", max_len=512)
            direction = _optional_str(args, "direction", max_len=16) or "both"
            if direction not in ("both", "in", "out"):
                raise InvalidParamsError("Parameter 'direction' must be one of: both, in, out")
            return get_links(self.cfg, page, direction=direction, exclude_prefixes=thin_excluded)

        if name == "recent":
            scope_arg = _optional_str(args, "scope", max_len=120)
            limit = _optional_int(args, "limit", 12, minimum=1, maximum=50)
            return {
                "items": recent_changes(
                    self.cfg,
                    scope=scope_arg,
                    limit=limit,
                    exclude_prefixes=thin_excluded,
                )
            }

        if name == "where":
            topic = _require_str(args, "topic", max_len=MAX_QUERY_CHARS)
            hits, ms = search_brain(self.cfg, topic, k=5, exclude_prefixes=thin_excluded)
            tasks = [
                t.to_dict()
                for t in list_tasks(self.cfg, status="all", exclude_prefixes=thin_excluded)
                if topic.lower() in t.slug.lower() or topic.lower() in t.title.lower() or topic.lower() in t.description.lower()
            ]
            return {"topic": topic, "tasks": tasks, "pointers": [h.to_dict() for h in hits], "elapsed_ms": ms}

        if name == "task_list":
            status = _optional_str(args, "status", max_len=32)
            return {"tasks": [t.to_dict() for t in list_tasks(self.cfg, status=status, exclude_prefixes=thin_excluded)]}

        if name == "task_lease":
            slug = _require_str(args, "slug", max_len=120)
            owner = _require_str(args, "owner", max_len=100)
            release = _optional_bool(args, "release", False)
            return lease_task(self.cfg, slug, owner=owner, release=release, record_pid=True)

        if name == "propose":
            title = _require_str(args, "title", max_len=300)
            body = _require_str(args, "body", max_len=256 * 1024)
            kind = _optional_str(args, "kind", max_len=32) or "note"
            if kind not in VALID_KINDS:
                raise InvalidParamsError(f"Parameter 'kind' must be one of: {', '.join(VALID_KINDS)}")
            raw_links = args.get("links")
            links_list: list[str] = []
            if raw_links is not None:
                if not isinstance(raw_links, list) or not all(isinstance(x, str) for x in raw_links):
                    raise InvalidParamsError("Parameter 'links' must be an array of strings")
                links_list = raw_links[:50]
            return propose_knowledge(
                self.cfg,
                title=title,
                body=body,
                kind=kind,
                links=links_list,
                caller="mcp",
                harness=self.harness,
            )

        if name == "health":
            return check_health(self.cfg, scope=self.scope)

        raise InvalidParamsError(f"Unknown tool: {name}")

    def handle_jsonrpc(self, request: Any) -> dict[str, Any] | None:
        if not isinstance(request, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
            }

        has_id = "id" in request
        req_id = request.get("id")
        if has_id and (isinstance(req_id, bool) or (req_id is not None and not isinstance(req_id, (str, int, float)))):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: 'id' must be a string, number, or null"},
            }

        method = request.get("method")
        if request.get("jsonrpc") != "2.0" or not isinstance(method, str) or not method:
            if not has_id:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid Request: jsonrpc='2.0' and string method required"},
            }

        # JSON-RPC 2.0 notification (no id field) must never receive a response
        if not has_id:
            if method == "initialize":
                return None
            return None

        raw_params = request.get("params")
        if raw_params is not None and not isinstance(raw_params, dict):
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid params: expected JSON object"},
            }
        params: dict[str, Any] = raw_params or {}
        thin_excluded = self.cfg.hidden_thin_dirs if self.scope == "thin" else None

        try:
            if method == "initialize":
                client_info = params.get("clientInfo")
                if isinstance(client_info, dict) and isinstance(client_info.get("name"), str) and client_info["name"].strip():
                    self.harness = _sanitize_ident(client_info["name"], self.harness)
                result: Any = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                    "serverInfo": {"name": "localbrain", "version": __version__},
                    "instructions": DATA_BOUNDARY_NOTE,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.tool_definitions()}
            elif method == "tools/call":
                tool_name = params.get("name")
                if not isinstance(tool_name, str) or not tool_name:
                    raise InvalidParamsError("Missing required string parameter: 'name'")
                tool_args = params.get("arguments")
                if tool_args is None:
                    tool_args = {}
                if not isinstance(tool_args, dict):
                    raise InvalidParamsError("Parameter 'arguments' must be a JSON object")
                payload = self.call_tool(tool_name, tool_args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, separators=(",", ":"))}],
                    "structuredContent": payload,
                    "isError": False,
                }
            elif method == "resources/list":
                result = {
                    "resources": [
                        {"uri": "brain://index", "name": "Brain Index Stats", "mimeType": "application/json"},
                        {"uri": "brain://graph", "name": "Knowledge Wikilink Graph", "mimeType": "application/json"},
                    ]
                }
            elif method == "resources/read":
                uri = params.get("uri")
                if not isinstance(uri, str) or not uri:
                    raise InvalidParamsError("Missing required string parameter: 'uri'")
                if uri == "brain://index":
                    data = index_stats(self.cfg)
                elif uri == "brain://graph":
                    data = get_graph(self.cfg, exclude_prefixes=thin_excluded)
                else:
                    raise ResourceNotFoundError(f"Unknown resource: {uri}")
                result = {
                    "contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data, indent=2)}]
                }
            elif method == "prompts/list":
                result = {
                    "prompts": [
                        {"name": "handoff", "description": "Checkpoint current work into a task note before switching machines."},
                        {"name": "pickup", "description": "Resume an active task lease and pull the latest context."},
                    ]
                }
            elif method == "prompts/get":
                pname = params.get("name")
                if not isinstance(pname, str) or not pname:
                    raise InvalidParamsError("Missing required string parameter: 'name'")
                if pname == "handoff":
                    text = "Update memory/tasks/<slug>.md with current State, Decisions, and Next Action, then run `localbrain sync push`."
                elif pname == "pickup":
                    text = "Run `localbrain sync pull`, acquire the lease via `task_lease`, and inspect linked wiki pages with `search` and `get`."
                else:
                    raise InvalidParamsError(f"Unknown prompt: {pname}")
                result = {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except InvalidParamsError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": str(exc)},
            }
        except ResourceNotFoundError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32002, "message": str(exc)},
            }
        except (SecurityError, PermissionError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc), "code": "SECURITY_DENIED"})}],
                    "isError": True,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }


def run_stdio(server: LocalBrainMCPServer) -> None:
    stream = sys.stdin.buffer
    for raw_line in stream:
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            text = stripped.decode("utf-8")
            req = json.loads(text)
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = server.handle_jsonrpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def _parse_host_hostname(raw_host: str) -> str:
    raw = raw_host.strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(f"http://{raw}")
        return (parsed.hostname or "").lower()
    except ValueError:
        return ""


def _parse_origin_hostname(raw_origin: str) -> tuple[str, str]:
    raw = raw_origin.strip()
    if not raw:
        return "", ""
    try:
        parsed = urlsplit(raw)
        return (parsed.scheme or "").lower(), (parsed.hostname or "").lower()
    except ValueError:
        return "", ""


def run_http(
    server: LocalBrainMCPServer,
    host: str = "127.0.0.1",
    port: int = 9447,
    *,
    bearer_token: str | None = None,
    allowed_hosts: tuple[str, ...] | None = None,
) -> None:
    # Lazy import keeps stdio MCP startup lean
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    token = bearer_token or os.environ.get("LOCALBRAIN_MCP_TOKEN") or None
    if host.strip().lower() not in LOOPBACK_HOSTS and not token:
        raise ValueError(
            f"Refusing to bind HTTP MCP server to non-loopback address '{host}' without LOCALBRAIN_MCP_TOKEN."
        )

    env_hosts = os.environ.get("LOCALBRAIN_MCP_ALLOWED_HOSTS", "")
    raw_allowlist = (
        allowed_hosts
        or tuple(h.strip().lower() for h in env_hosts.split(",") if h.strip())
        or ("127.0.0.1", "localhost", "::1")
    )
    host_allowlist = {h.strip("[]").lower() for h in raw_allowlist if h.strip("[]")}

    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def _send_json(self, status: int, data: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
            payload = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            self._send_json(
                405,
                {"error": "Method not allowed. Use POST /mcp with application/json."},
                {"Allow": "POST"},
            )

        def do_POST(self) -> None:  # noqa: N802
            req_host = _parse_host_hostname(self.headers.get("Host") or "")
            if not req_host or req_host not in host_allowlist:
                self._send_json(403, {"error": "Forbidden Host header (DNS rebinding protection)"})
                return
            origin = (self.headers.get("Origin") or "").strip()
            if origin:
                scheme, origin_host = _parse_origin_hostname(origin)
                if scheme not in ("http", "https") or origin_host not in host_allowlist:
                    self._send_json(403, {"error": "Forbidden Origin header"})
                    return
            if token:
                auth = self.headers.get("Authorization") or ""
                expected = f"Bearer {token}"
                if not hmac.compare_digest(auth, expected):
                    self._send_json(401, {"error": "Unauthorized"})
                    return
            if self.path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return
            ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if ctype != "application/json":
                self._send_json(415, {"error": "Unsupported Media Type: expected application/json"})
                return
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                self._send_json(400, {"error": "Missing Content-Length header"})
                return
            try:
                length = int(raw_len.strip())
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length header"})
                return
            if length < 0:
                self._send_json(400, {"error": "Negative Content-Length header"})
                return
            if length > MAX_HTTP_BODY_BYTES:
                self._send_json(413, {"error": f"Payload too large (max {MAX_HTTP_BODY_BYTES} bytes)"})
                return

            body = self.rfile.read(length)
            try:
                req = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError) as exc:
                self._send_json(
                    400,
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                )
                return

            resp = server.handle_jsonrpc(req)
            if resp is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(200, resp)

        def log_message(self, format: str, *args: object) -> None:
            return

    httpd = ThreadingHTTPServer((host, port), Handler)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="localbrain-mcp", description="LocalBrain MCP Server")
    parser.add_argument("--root", help="Path to brain vault directory")
    parser.add_argument("--scope", choices=("full", "thin"), default=os.environ.get("LOCALBRAIN_MCP_SCOPE", "full"))
    parser.add_argument("--readonly", action="store_true", default=os.environ.get("LOCALBRAIN_MCP_READONLY") == "1")
    parser.add_argument("--http", action="store_true", help="Serve Streamable HTTP on localhost instead of stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9447)
    parser.add_argument("--list", action="store_true", help="Print enabled tools and exit")
    args = parser.parse_args(argv)

    cfg = load_config(args.root)
    server = LocalBrainMCPServer(cfg, scope=args.scope, readonly=args.readonly)
    if args.list:
        print(json.dumps({"scope": args.scope, "readonly": args.readonly, "tools": server.tool_definitions()}, indent=2))
        return 0
    if args.http:
        run_http(server, host=args.host, port=args.port)
    else:
        run_stdio(server)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
