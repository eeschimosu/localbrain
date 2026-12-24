"""Atomic file-locked task leases with TTL and local PID liveness detection."""

from __future__ import annotations

import fcntl
import os
import re
import socket
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import BrainConfig
from .parser import parse_frontmatter

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")
OWNER_RE = re.compile(r"^[A-Za-z0-9@._:/-]{1,80}$")


@dataclass(frozen=True)
class TaskSummary:
    slug: str
    path: str
    title: str
    status: str
    owner: str
    lease_until: str
    lease_active: bool
    updated: str
    description: str

    def to_dict(self) -> dict:
        return asdict(self)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _is_lease_live(fm: dict[str, str], now: datetime) -> bool:
    owner = fm.get("owner", "").strip()
    until = _parse_iso(fm.get("lease_until", ""))
    if not owner or not until or until <= now:
        return False
    holder_host = fm.get("lease_host", "").strip().lower()
    holder_pid_str = fm.get("lease_pid", "").strip()
    local_host = socket.gethostname().split(".")[0].lower()
    if holder_host == local_host and holder_pid_str.isdigit():
        if not _pid_alive(int(holder_pid_str)):
            return False
    return True


def list_tasks(
    cfg: BrainConfig,
    *,
    status: str | None = None,
    exclude_prefixes: tuple[str, ...] | None = None,
) -> list[TaskSummary]:
    if exclude_prefixes and "memory" in {p.casefold() for p in exclude_prefixes}:
        return []
    tasks_dir = cfg.root / "memory" / "tasks"
    if not tasks_dir.is_dir() or tasks_dir.is_symlink():
        return []
    root_real = cfg.root.resolve()
    now = _now_utc()
    out: list[TaskSummary] = []
    for path in sorted(tasks_dir.glob("*.md")):
        if path.name.lower() == "readme.md" or path.is_symlink():
            continue
        try:
            path.resolve().relative_to(root_real)
            text = path.read_text(encoding="utf-8", errors="ignore")
        except (ValueError, OSError):
            continue
        fm, body, _ = parse_frontmatter(text)
        st = fm.get("status", "open").lower()
        if status and status != "all" and st != status.lower():
            continue
        if status is None and st == "done":
            continue
        title = fm.get("title") or path.stem.replace("-", " ").title()
        desc = fm.get("description") or next(
            (ln.strip() for ln in body.splitlines() if ln.strip() and not ln.startswith("#")),
            "",
        )
        out.append(
            TaskSummary(
                slug=path.stem,
                path=path.relative_to(cfg.root).as_posix(),
                title=title,
                status=st,
                owner=fm.get("owner", ""),
                lease_until=fm.get("lease_until", ""),
                lease_active=_is_lease_live(fm, now),
                updated=fm.get("updated", ""),
                description=desc[:180],
            )
        )
    return out


def _update_frontmatter_lines(text: str, updates: dict[str, str]) -> str:
    if not text.startswith("---\n"):
        fm_lines = ["---"] + [f"{k}: {v}" for k, v in updates.items() if v] + ["---", ""]
        return "\n".join(fm_lines) + text
    end_idx = text.find("\n---", 4)
    if end_idx == -1:
        return text
    fm_block = text[4:end_idx]
    rest = text[end_idx:]
    lines = fm_block.splitlines()
    remaining = dict(updates)
    managed_keys = set(updates.keys())
    new_lines: list[str] = []
    for line in lines:
        if ":" in line and not line.startswith(" "):
            key = line.split(":", 1)[0].strip().lower()
            if key in managed_keys:
                if key in remaining:
                    val = remaining.pop(key)
                    if val:
                        new_lines.append(f"{key}: {val}")
                # Drop any duplicate occurrences of managed keys (e.g. after merge=lines)
                continue
        new_lines.append(line)
    for k, v in remaining.items():
        if v:
            new_lines.append(f"{k}: {v}")
    return "---\n" + "\n".join(new_lines) + rest


def lease_task(
    cfg: BrainConfig,
    slug: str,
    *,
    owner: str,
    release: bool = False,
    ttl_minutes: int | None = None,
    record_pid: bool = True,
) -> dict:
    if not SLUG_RE.match(slug):
        raise ValueError(f"Invalid task slug: {slug}")
    if not OWNER_RE.match(owner):
        raise ValueError(f"Invalid owner identifier: {owner}")

    tasks_dir = cfg.root / "memory" / "tasks"
    if tasks_dir.is_symlink():
        raise PermissionError("Refusing symlinked tasks directory")
    task_file = tasks_dir / f"{slug}.md"
    if task_file.is_symlink():
        raise PermissionError(f"Refusing symlinked task file: memory/tasks/{slug}.md")
    if not task_file.is_file():
        raise FileNotFoundError(f"Task not found: memory/tasks/{slug}.md")
    try:
        task_file.resolve().relative_to(cfg.root.resolve())
    except ValueError as exc:
        raise PermissionError("Task file escapes brain root") from exc

    lock_path = cfg.index_path.parent / "lease.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            now = _now_utc()
            text = task_file.read_text(encoding="utf-8")
            fm, _, _ = parse_frontmatter(text)
            live = _is_lease_live(fm, now)
            current_owner = fm.get("owner", "").strip()

            if release:
                if live and current_owner != owner:
                    return {
                        "ok": False,
                        "error": f"Cannot release lease held by {current_owner}",
                        "slug": slug,
                        "owner": current_owner,
                    }
                updated = _update_frontmatter_lines(
                    text,
                    {
                        "owner": "",
                        "lease_until": "",
                        "lease_host": "",
                        "lease_pid": "",
                        "updated": now.strftime("%Y-%m-%d"),
                    },
                )
                _atomic_write(task_file, updated)
                return {"ok": True, "action": "released", "slug": slug, "owner": ""}

            if live and current_owner != owner:
                return {
                    "ok": False,
                    "error": f"Lease already held by {current_owner} until {fm.get('lease_until')}",
                    "slug": slug,
                    "owner": current_owner,
                    "lease_until": fm.get("lease_until"),
                }

            # Enforce per-owner lease cap
            held = sum(
                1
                for t in list_tasks(cfg, status="all")
                if t.lease_active and t.owner == owner and t.slug != slug
            )
            if held >= cfg.max_leases_per_owner:
                return {
                    "ok": False,
                    "error": f"Owner {owner} already holds {held}/{cfg.max_leases_per_owner} active leases",
                    "slug": slug,
                }

            ttl = ttl_minutes or cfg.lease_ttl_minutes
            until_iso = (now + timedelta(minutes=ttl)).strftime("%Y-%m-%dT%H:%M:%SZ")
            local_host = socket.gethostname().split(".")[0].lower()
            updated = _update_frontmatter_lines(
                text,
                {
                    "owner": owner,
                    "lease_until": until_iso,
                    "lease_host": local_host,
                    "lease_pid": str(os.getpid()) if record_pid else "",
                    "updated": now.strftime("%Y-%m-%d"),
                },
            )
            _atomic_write(task_file, updated)
            action = "renewed" if (live and current_owner == owner) else "acquired"
            return {
                "ok": True,
                "action": action,
                "slug": slug,
                "owner": owner,
                "lease_until": until_iso,
            }
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def _atomic_write(path: Path, content: str) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=".lease-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
