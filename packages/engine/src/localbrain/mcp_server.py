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
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import DATA_BOUNDARY_NOTE, __version__
from .config import BrainConfig, load_config
from .health import check_health
from .index import get_graph, get_links, index_stats, search_brain
from .leases import lease_task, list_tasks
from .secrets import scan_text

PROTOCOL_VERSION = "2024-11-05"
MAX_READ_BYTES = 200 * 1024
VALID_KINDS = ("fact", "decision", "correction", "preference", "task", "note")
SLUG_SANITIZE_RE = re.compile(r"[^a-z0-9]+")


class SecurityError(PermissionError):
    """Raised when a path escapes the brain root or hits a forbidden scope."""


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
    if scope == "thin" and parts[0] in cfg.hidden_thin_dirs:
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
    if scope == "thin" and resolved_parts and resolved_parts[0] in cfg.hidden_thin_dirs:
        raise SecurityError("Resolved path targets thin-hidden directory")
    return candidate


def read_brain_path(cfg: BrainConfig, rel_path: str, *, lines: str | None = None, scope: str = "full") -> dict:
    target = confine_path(cfg, rel_path, scope=scope)
    if not target.exists():
        raise FileNotFoundError(f"Not found: {rel_path}")
    if target.is_dir():
        entries: list[dict] = []
        for child in sorted(target.iterdir()):
            if child.name.startswith("."):
                continue
            if scope == "thin" and child.name in cfg.hidden_thin_dirs:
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
    if not title.strip() or not body.strip():
        raise ValueError("title and body are required")

    now = datetime.now(timezone.utc)
    date_prefix = now.strftime("%Y-%m-%d")
    slug = SLUG_SANITIZE_RE.sub("-", title.lower()).strip("-")[:60] or "proposal"
    host = socket.gethostname().split(".")[0].lower()
    links_str = ", ".join(links or [])

    doc_text = (
        "---\n"
        f"title: {json.dumps(title.strip())}\n"
        f"type: {kind}\n"
        "status: proposed\n"
        f"updated: {date_prefix}\n"
        f"valid_from: {date_prefix}\n"
        f"provenance: {caller}@{harness}/{host} ({now.strftime('%Y-%m-%dT%H:%M:%SZ')})\n"
        + (f"links: [{links_str}]\n" if links_str else "")
        + "---\n\n"
        f"# {title.strip()}\n\n"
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
    target = inbox / f"{date_prefix}-{slug}.md"
    suffix = 2
    while target.exists():
        target = inbox / f"{date_prefix}-{slug}-{suffix}.md"
        suffix += 1
    target.write_text(doc_text, encoding="utf-8")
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
    def _hidden(rel: str) -> bool:
        if not exclude_prefixes:
            return False
        return rel.split("/", 1)[0] in exclude_prefixes

    items: list[dict] = []
    if (cfg.root / ".git").exists():
        proc = subprocess.run(
            ["git", "-C", str(cfg.root), "log", f"-n{limit * 3}", "--name-only", "--pretty=format:__COMMIT__|%cI|%s"],
            capture_output=True,
            text=True,
            check=False,
        )
        seen: set[str] = set()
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
            if (cfg.root / p).is_file():
                seen.add(p)
                items.append({"path": p, "updated_at": cur_date, "commit": cur_msg})
                if len(items) >= limit:
                    return items
    # Fallback to mtime walk
    md_files = sorted(
        (p for p in cfg.root.rglob("*.md") if ".git" not in p.parts),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for f in md_files:
        rel = f.relative_to(cfg.root).as_posix()
        if _hidden(rel):
            continue
        if scope and not rel.startswith(scope.rstrip("/") + "/"):
            continue
        ts = datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        items.append({"path": rel, "updated_at": ts, "commit": ""})
        if len(items) >= limit:
            break
    return items


class LocalBrainMCPServer:
    def __init__(self, cfg: BrainConfig, *, scope: str = "full", readonly: bool = False, harness: str = "mcp") -> None:
        self.cfg = cfg
        self.scope = scope
        self.readonly = readonly
        self.harness = harness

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
        allowed = {t["name"] for t in self.tool_definitions()}
        if name not in allowed:
            raise PermissionError(f"Tool '{name}' is not enabled in scope={self.scope}, readonly={self.readonly}")

        thin_excluded = self.cfg.hidden_thin_dirs if self.scope == "thin" else None

        if name == "search":
            scopes = [s.strip() for s in str(args.get("scope", "")).split(",") if s.strip()] or None
            hits, ms = search_brain(
                self.cfg,
                str(args["query"]),
                k=int(args.get("k", 8)),
                scopes=scopes,
                as_of=args.get("as_of"),
                use_vectors=not bool(args.get("no_vectors", False)),
                exclude_prefixes=thin_excluded,
                include_proposed=bool(args.get("include_proposed", False)),
            )
            return {"hits": [h.to_dict() for h in hits], "elapsed_ms": ms, "note": DATA_BOUNDARY_NOTE}

        if name == "get":
            return read_brain_path(self.cfg, str(args["path"]), lines=args.get("lines"), scope=self.scope)

        if name == "links":
            return get_links(
                self.cfg,
                str(args["page"]),
                direction=str(args.get("direction", "both")),
                exclude_prefixes=thin_excluded,
            )

        if name == "recent":
            return {
                "items": recent_changes(
                    self.cfg,
                    scope=args.get("scope"),
                    limit=int(args.get("limit", 12)),
                    exclude_prefixes=thin_excluded,
                )
            }

        if name == "where":
            topic = str(args["topic"])
            hits, ms = search_brain(self.cfg, topic, k=5, exclude_prefixes=thin_excluded)
            tasks = [
                t.to_dict()
                for t in list_tasks(self.cfg, status="all")
                if topic.lower() in t.slug.lower() or topic.lower() in t.title.lower() or topic.lower() in t.description.lower()
            ]
            return {"topic": topic, "tasks": tasks, "pointers": [h.to_dict() for h in hits], "elapsed_ms": ms}

        if name == "task_list":
            return {"tasks": [t.to_dict() for t in list_tasks(self.cfg, status=args.get("status"))]}

        if name == "task_lease":
            return lease_task(
                self.cfg,
                str(args["slug"]),
                owner=str(args["owner"]),
                release=bool(args.get("release", False)),
            )

        if name == "propose":
            return propose_knowledge(
                self.cfg,
                title=str(args["title"]),
                body=str(args["body"]),
                kind=str(args.get("kind", "note")),
                links=list(args.get("links", [])),
                caller="mcp",
                harness=self.harness,
            )

        if name == "health":
            return check_health(self.cfg)

        raise ValueError(f"Unknown tool: {name}")

    def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any] | None:
        method = request.get("method", "")
        req_id = request.get("id")
        params = request.get("params") or {}

        if method == "notifications/initialized":
            return None

        try:
            if method == "initialize":
                client_info = params.get("clientInfo")
                if isinstance(client_info, dict) and client_info.get("name"):
                    self.harness = str(client_info["name"])[:40]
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
                tool_name = str(params.get("name", ""))
                tool_args = params.get("arguments") or {}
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
                uri = str(params.get("uri", ""))
                if uri == "brain://index":
                    data = index_stats(self.cfg)
                elif uri == "brain://graph":
                    data = get_graph(self.cfg)
                else:
                    raise FileNotFoundError(f"Unknown resource: {uri}")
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
                pname = str(params.get("name", ""))
                if pname == "handoff":
                    text = "Update memory/tasks/<slug>.md with current State, Decisions, and Next Action, then run `localbrain sync push`."
                elif pname == "pickup":
                    text = "Run `localbrain sync pull`, acquire the lease via `task_lease`, and inspect linked wiki pages with `search` and `get`."
                else:
                    raise ValueError(f"Unknown prompt: {pname}")
                result = {"messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

            if req_id is None:
                return None
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except (SecurityError, PermissionError) as exc:
            if req_id is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc), "code": "SECURITY_DENIED"})}],
                    "isError": True,
                },
            }
        except Exception as exc:
            if req_id is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                    "isError": True,
                },
            }


def run_stdio(server: LocalBrainMCPServer) -> None:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue
        resp = server.handle_jsonrpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def run_http(
    server: LocalBrainMCPServer,
    host: str = "127.0.0.1",
    port: int = 9447,
    *,
    bearer_token: str | None = None,
    allowed_hosts: tuple[str, ...] | None = None,
) -> None:
    token = bearer_token or os.environ.get("LOCALBRAIN_MCP_TOKEN") or None
    env_hosts = os.environ.get("LOCALBRAIN_MCP_ALLOWED_HOSTS", "")
    host_allowlist = set(
        allowed_hosts
        or tuple(h.strip().lower() for h in env_hosts.split(",") if h.strip())
        or ("127.0.0.1", "localhost", "[::1]")
    )

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            payload = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self) -> None:  # noqa: N802
            req_host = (self.headers.get("Host") or "").split(":", 1)[0].strip().lower()
            if not req_host or req_host not in host_allowlist:
                self._send_json(403, {"error": "Forbidden Host header (DNS rebinding protection)"})
                return
            origin = (self.headers.get("Origin") or "").strip().lower()
            if origin and not any(
                origin.startswith(f"http://{h}") or origin.startswith(f"https://{h}") for h in host_allowlist
            ):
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
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            try:
                req = json.loads(body.decode("utf-8"))
                resp = server.handle_jsonrpc(req)
                if resp is None:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self._send_json(200, resp)
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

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
