"""LocalBrain CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import load_config
from .connect import HARNESSES, connect_harnesses
from .embeddings import serve_embed_daemon
from .eval import run_eval
from .health import check_health
from .index import build_or_update_index, get_graph, get_links, index_stats, lint_brain, search_brain
from .init_brain import init_brain
from .leases import lease_task, list_tasks
from .mcp_server import LocalBrainMCPServer, SecurityError, propose_knowledge, read_brain_path, recent_changes, run_http, run_stdio
from .sync import init_bare_remote, merge_lines_files, sync_pull, sync_push, sync_status


def _emit(data: object, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2))
    elif isinstance(data, str):
        print(data)
    else:
        print(json.dumps(data, indent=2))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="localbrain",
        description="Local-first, git-synced AI memory appliance (SQLite FTS5 + ONNX + MCP).",
    )
    p.add_argument("--version", action="version", version=f"localbrain {__version__}")
    p.add_argument("--root", default=None, help="Brain vault root directory (default: auto-detect brain.toml or ~/brain)")
    p.add_argument("--json", action="store_true", default=False, dest="as_json", help="Emit machine-readable JSON")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help="Brain vault root directory")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, dest="as_json", help="Emit machine-readable JSON")

    sub = p.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", parents=[common], help="Initialize a new LocalBrain vault")
    p_init.add_argument("path", nargs="?", default="./my-brain", help="Target directory")
    p_init.add_argument("--empty", action="store_true", help="Create empty vault without sample docs")
    p_init.add_argument("--no-git", action="store_true", help="Skip git init")

    # index
    p_idx = sub.add_parser("index", parents=[common], help="Build, update, inspect, or lint the local SQLite index")
    idx_sub = p_idx.add_subparsers(dest="index_cmd", required=True)
    idx_sub.add_parser("build", parents=[common], help="Rebuild index from scratch")
    idx_sub.add_parser("update", parents=[common], help="Incrementally index new/changed/deleted files")
    idx_sub.add_parser("stats", parents=[common], help="Show index statistics")
    idx_sub.add_parser("lint", parents=[common], help="Report missing frontmatter, unresolved links, dangling supersessions")
    idx_sub.add_parser("graph", parents=[common], help="Dump wikilink and supersession graph JSON")

    # search
    p_q = sub.add_parser("search", aliases=["q"], parents=[common], help="Hybrid FTS5 + vector search (supersession-aware)")
    p_q.add_argument("query", nargs="+", help="Search query")
    p_q.add_argument("--k", "--limit", type=int, default=8, dest="k")
    p_q.add_argument("--scope", help="Comma-separated scopes: wiki,memory,tasks,gaps")
    p_q.add_argument("--as-of", help="Time-travel date YYYY-MM-DD")
    p_q.add_argument("--no-vectors", action="store_true")

    # get
    p_get = sub.add_parser("get", parents=[common], help="Read a note or list a directory inside the brain")
    p_get.add_argument("path")
    p_get.add_argument("--lines", help="Line range e.g. 1-40")

    # links
    p_links = sub.add_parser("links", parents=[common], help="Show incoming and outgoing [[wikilinks]]")
    p_links.add_argument("page")
    p_links.add_argument("--direction", choices=("both", "in", "out"), default="both")

    # recent
    p_rec = sub.add_parser("recent", parents=[common], help="Show recently changed notes")
    p_rec.add_argument("--scope")
    p_rec.add_argument("--limit", type=int, default=12)

    # propose
    p_prop = sub.add_parser("propose", parents=[common], help="Propose a new note into inbox/ (secret-scanned)")
    p_prop.add_argument("--title", required=True)
    p_prop.add_argument("--body", default=None)
    p_prop.add_argument("--body-stdin", action="store_true", help="Read proposal body from stdin")
    p_prop.add_argument("--kind", default="note")
    p_prop.add_argument("--links", default="")

    # task
    p_task = sub.add_parser("task", parents=[common], help="Task ledger and atomic leases")
    t_sub = p_task.add_subparsers(dest="task_cmd", required=True)
    p_tl = t_sub.add_parser("list", parents=[common], help="List tasks")
    p_tl.add_argument("--status")
    p_tlease = t_sub.add_parser("lease", parents=[common], help="Acquire, renew, or release a task lease")
    p_tlease.add_argument("slug")
    p_tlease.add_argument("--owner", required=True)
    p_tlease.add_argument("--release", action="store_true")

    # sync
    p_sync = sub.add_parser("sync", parents=[common], help="Conflict-free git sync with gitleaks pre-push guard")
    s_sub = p_sync.add_subparsers(dest="sync_cmd", required=True)
    s_sub.add_parser("status", parents=[common], help="Show git sync status")
    s_sub.add_parser("pull", parents=[common], help="Pull and merge from first reachable remote")
    p_spush = s_sub.add_parser("push", parents=[common], help="Secret-scan, commit, merge, and push to all remotes")
    p_spush.add_argument("-m", "--message")
    p_spush.add_argument("--dry-run", action="store_true")
    p_sml = s_sub.add_parser("merge-lines", parents=[common], help="Internal git merge=lines driver (%%O %%A %%B)")
    p_sml.add_argument("base")
    p_sml.add_argument("ours")
    p_sml.add_argument("theirs")
    p_sbare = s_sub.add_parser("init-bare", parents=[common], help="Create a bare git remote for LAN/Tailscale failover")
    p_sbare.add_argument("path")

    # health
    sub.add_parser("health", parents=[common], help="Run vault health and security diagnostics")

    # eval
    p_eval = sub.add_parser("eval", parents=[common], help="Run recall + latency benchmark suite")
    p_eval.add_argument("--file", help="Path to recall JSON file")
    p_eval.add_argument("--k", type=int, default=3)
    p_eval.add_argument("--no-vectors", action="store_true")
    p_eval.add_argument("--budget-ms", type=float, default=50.0)

    # connect
    p_conn = sub.add_parser("connect", parents=[common], help="Generate or install MCP config for AI harnesses")
    p_conn.add_argument("--harness", choices=(*HARNESSES, "all"), default="all")
    p_conn.add_argument("--scope", choices=("full", "thin"), default="full")
    p_conn.add_argument("--readonly", action="store_true", default=False)
    p_conn.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    p_conn.add_argument("--apply", action="store_true", help="Write config to harness file (default: dry-run)")

    # mcp
    p_mcp = sub.add_parser("mcp", parents=[common], help="Run the LocalBrain MCP server (stdio or HTTP)")
    p_mcp.add_argument("--scope", choices=("full", "thin"), default="full")
    p_mcp.add_argument("--readonly", action="store_true")
    p_mcp.add_argument("--http", action="store_true")
    p_mcp.add_argument("--host", default="127.0.0.1")
    p_mcp.add_argument("--port", type=int, default=9447)
    p_mcp.add_argument("--list", action="store_true")

    # embed-serve
    sub.add_parser("embed-serve", parents=[common], help="Run resident Unix-socket embedder daemon")

    return p


def _emit_error(message: str, code: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"ok": False, "error": message, "code": code}, indent=2))
    else:
        print(f"localbrain: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = bool(args.as_json)
    try:
        return _dispatch(args, as_json)
    except SecurityError as exc:
        _emit_error(str(exc), "SECURITY_DENIED", as_json)
        return 3
    except FileNotFoundError as exc:
        _emit_error(str(exc), "NOT_FOUND", as_json)
        return 1
    except ValueError as exc:
        _emit_error(str(exc), "INVALID_ARGUMENT", as_json)
        return 2


def _dispatch(args: argparse.Namespace, as_json: bool) -> int:

    if args.command == "init":
        res = init_brain(Path(args.path), sample=not args.empty, git_init=not args.no_git)
        _emit(res, as_json)
        return 0

    if args.command == "sync" and args.sync_cmd == "merge-lines":
        return merge_lines_files(Path(args.base), Path(args.ours), Path(args.theirs))

    cfg = load_config(args.root)

    if args.command == "index":
        if args.index_cmd == "build":
            _emit(build_or_update_index(cfg, rebuild=True, embed=True), as_json)
        elif args.index_cmd == "update":
            _emit(build_or_update_index(cfg, rebuild=False, embed=True), as_json)
        elif args.index_cmd == "stats":
            _emit(index_stats(cfg), as_json)
        elif args.index_cmd == "lint":
            _emit(lint_brain(cfg), as_json)
        elif args.index_cmd == "graph":
            _emit(get_graph(cfg), as_json)
        return 0

    if args.command in ("search", "q"):
        query = " ".join(args.query)
        scopes = [s.strip() for s in args.scope.split(",") if s.strip()] if args.scope else None
        hits, elapsed_ms = search_brain(
            cfg,
            query,
            k=args.k,
            scopes=scopes,
            as_of=args.as_of,
            use_vectors=not args.no_vectors,
        )
        if as_json:
            _emit({"query": query, "elapsed_ms": elapsed_ms, "hits": [h.to_dict() for h in hits]}, True)
            return 0
        if not hits:
            print(f"No hits for '{query}' ({elapsed_ms} ms)")
            return 1
        print(f"Found {len(hits)} hit(s) in {elapsed_ms} ms:")
        for idx, h in enumerate(hits, start=1):
            sup = f" [SUPERSEDED by {h.superseded_by}]" if h.superseded_by else ""
            arms = "+".join(h.arms)
            loc = f":{h.line}" if h.line else ""
            print(f"  {idx}. {h.path}{loc}  ({arms}, {h.score:.4f}){sup}")
            print(f"     {h.title} — {h.description[:100]}")
        return 0

    if args.command == "get":
        res = read_brain_path(cfg, args.path, lines=args.lines)
        if as_json:
            _emit(res, True)
        elif res["type"] == "dir":
            for e in res["entries"]:
                print(f"{e['type']:4s}  {e['path']}")
        else:
            print(res["content"])
        return 0

    if args.command == "links":
        _emit(get_links(cfg, args.page, direction=args.direction), as_json)
        return 0

    if args.command == "recent":
        _emit(recent_changes(cfg, scope=args.scope, limit=args.limit), as_json)
        return 0

    if args.command == "propose":
        body = sys.stdin.read() if args.body_stdin else (args.body or "")
        if not body.strip():
            raise ValueError("Proposal body must not be empty")
        links = [x.strip() for x in args.links.split(",") if x.strip()]
        res = propose_knowledge(cfg, title=args.title, body=body, kind=args.kind, links=links, caller="cli", harness="cli")
        _emit(res, as_json)
        return 0

    if args.command == "task":
        if args.task_cmd == "list":
            _emit([t.to_dict() for t in list_tasks(cfg, status=args.status)], as_json)
            return 0
        # CLI exits immediately, so rely on TTL rather than a short-lived PID
        res = lease_task(cfg, args.slug, owner=args.owner, release=args.release, record_pid=False)
        _emit(res, as_json)
        return 0 if res.get("ok") else 1

    if args.command == "sync":
        if args.sync_cmd == "status":
            _emit(sync_status(cfg), as_json)
            return 0
        if args.sync_cmd == "pull":
            res = sync_pull(cfg)
            _emit(res.to_dict(), as_json)
            return 0 if res.ok else 1
        if args.sync_cmd == "push":
            res = sync_push(cfg, message=args.message, dry_run=args.dry_run)
            _emit(res.to_dict(), as_json)
            return 0 if res.ok else 1
        if args.sync_cmd == "init-bare":
            dest = init_bare_remote(cfg.root, Path(args.path))
            _emit({"bare_remote": str(dest)}, as_json)
            return 0

    if args.command == "health":
        res = check_health(cfg)
        _emit(res, as_json)
        return 0 if res["verdict"] != "FAIL" else 1

    if args.command == "eval":
        res = run_eval(
            cfg,
            eval_file=Path(args.file) if args.file else None,
            k=args.k,
            use_vectors=not args.no_vectors,
            p95_budget_ms=args.budget_ms,
        )
        _emit(res, as_json)
        return 0 if res["within_budget"] else 1

    if args.command == "connect":
        res = connect_harnesses(
            cfg,
            target=args.harness,
            dry_run=not args.apply,
            scope=args.scope,
            readonly=bool(args.readonly),
            transport=args.transport,
        )
        _emit(res, as_json)
        if args.apply and args.transport == "http" and res and res[0].get("serve_command"):
            print(f"Start the server: {res[0]['serve_command']}", file=sys.stderr)
        return 0

    if args.command == "mcp":
        server = LocalBrainMCPServer(cfg, scope=args.scope, readonly=args.readonly)
        if args.list:
            _emit({"scope": args.scope, "readonly": args.readonly, "tools": server.tool_definitions()}, True)
            return 0
        if args.http:
            run_http(server, host=args.host, port=args.port)
        else:
            run_stdio(server)
        return 0

    if args.command == "embed-serve":
        serve_embed_daemon(cfg.socket_path, backend=cfg.embed_backend, onnx_model_dir=cfg.onnx_model_dir)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
