"""Diagnostics and health verdict for a LocalBrain vault."""

from __future__ import annotations

from .config import BrainConfig
from .embeddings import SocketEmbedClient
from .index import index_stats, lint_brain
from .secrets import resolve_gitleaks
from .sync import sync_status


def check_health(cfg: BrainConfig, *, scope: str = "full") -> dict:
    warnings: list[str] = []
    failures: list[str] = []

    if not cfg.root.is_dir():
        return {
            "verdict": "FAIL",
            "root": "<redacted>" if scope == "thin" else str(cfg.root),
            "warnings": [],
            "failures": ["Brain root does not exist"],
        }

    stats = index_stats(cfg)
    lint = lint_brain(cfg)
    git = sync_status(cfg)
    gitleaks = resolve_gitleaks(cfg.gitleaks_bin)
    daemon_alive = SocketEmbedClient(cfg.socket_path).is_alive()

    inbox_dir = cfg.root / "inbox"
    inbox_pending = len(list(inbox_dir.glob("*.md"))) if inbox_dir.is_dir() else 0

    if stats["total_docs"] == 0:
        warnings.append("Brain has 0 indexed documents")
    if stats["vector_coverage"] < 1.0 and stats["total_docs"] > 0:
        warnings.append(f"Vector coverage is {round(stats['vector_coverage'] * 100, 1)}% (< 100%)")
    if stats["wal_bytes"] > 16 * 1024 * 1024:
        warnings.append(f"SQLite WAL is large ({round(stats['wal_bytes'] / (1024 * 1024), 1)} MB)")
    if lint["dangling_supersession"]:
        warnings.append(f"{len(lint['dangling_supersession'])} dangling superseded_by reference(s)")
    if lint["unresolved_links"]:
        warnings.append(f"{len(lint['unresolved_links'])} unresolved [[wikilink]](s)")
    if inbox_pending > 0:
        warnings.append(f"{inbox_pending} pending proposal(s) in inbox/ awaiting review")
    if not gitleaks:
        warnings.append("gitleaks CLI not found on PATH (built-in regex secret guard remains active)")
    if not git["is_git"]:
        warnings.append("Brain folder is not a git repository (sync disabled)")

    verdict = "FAIL" if failures else ("WARN" if warnings else "OK")
    if scope == "thin":
        return {
            "verdict": verdict,
            "name": cfg.name,
            "counts": {
                "total_docs": stats["total_docs"],
                "vector_coverage": stats["vector_coverage"],
                "inbox_pending": inbox_pending,
                "dirty_count": len(git.get("dirty_files", [])),
                "warning_count": len(warnings),
                "failure_count": len(failures),
            },
            "security": {
                "gitleaks_installed": bool(gitleaks),
                "builtin_secret_guard": True,
            },
            "embed_daemon_alive": daemon_alive,
        }
    return {
        "verdict": verdict,
        "root": str(cfg.root),
        "name": cfg.name,
        "stats": stats,
        "lint_summary": {
            "missing_status": len(lint["missing_status"]),
            "missing_updated": len(lint["missing_updated"]),
            "dangling_supersession": len(lint["dangling_supersession"]),
            "unresolved_links": len(lint["unresolved_links"]),
            "duplicate_topics": len(lint["duplicate_topics"]),
        },
        "git": git,
        "security": {
            "gitleaks_installed": bool(gitleaks),
            "gitleaks_path": gitleaks,
            "builtin_secret_guard": True,
        },
        "embed_daemon_alive": daemon_alive,
        "inbox_pending": inbox_pending,
        "warnings": warnings,
        "failures": failures,
    }
