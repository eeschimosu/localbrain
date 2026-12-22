"""Conflict-free multi-remote git sync with merge=lines 3-way driver and pre-push secret guard."""

from __future__ import annotations

import os
import socket
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import BrainConfig
from .secrets import SecretFinding, scan_paths

GITATTRIBUTES_RULES = """\
# LocalBrain conflict-free merge rules (installed by `localbrain sync`)
MEMORY.md merge=lines
memory/MEMORY.md merge=lines
memory/tasks/*.md merge=lines
memory/gaps/*.log merge=union
inbox/*.md merge=union
"""


@dataclass(frozen=True)
class SyncResult:
    ok: bool
    mode: str
    message: str
    committed: bool = False
    pushed_remotes: tuple[str, ...] = ()
    failed_remotes: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    secret_findings: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


def _git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def merge_lines_files(base_path: Path, ours_path: Path, theirs_path: Path) -> int:
    """3-way line merge: drops base lines deleted by either side, keeps ours, appends theirs' new lines.

    Unlike `merge=union`, deleted lines stay deleted instead of resurrecting.
    Writes merged result back into `ours_path` (matching git merge driver `%O %A %B`).
    """
    marker_len = 31
    proc = subprocess.run(
        [
            "git",
            "merge-file",
            "-p",
            "--diff3",
            f"--marker-size={marker_len}",
            "-L",
            "ours",
            "-L",
            "base",
            "-L",
            "theirs",
            str(ours_path),
            str(base_path),
            str(theirs_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        ours_path.write_text(proc.stdout, encoding="utf-8")
        return 0
    if proc.returncode >= 128:
        return proc.returncode

    lt = "<" * marker_len + " "
    bar = "|" * marker_len + " "
    eq = "=" * marker_len
    gt = ">" * marker_len + " "

    out_lines: list[str] = []
    state = 0  # 0 normal, 1 ours, 2 base, 3 theirs
    ours_buf: list[str] = []
    base_set: set[str] = set()
    theirs_buf: list[str] = []

    for line in proc.stdout.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if state == 0 and stripped.startswith(lt):
            state = 1
            ours_buf = []
            base_set = set()
            theirs_buf = []
            continue
        if state == 1 and stripped.startswith(bar):
            state = 2
            continue
        if state == 2 and stripped == eq:
            state = 3
            continue
        if state == 3 and stripped.startswith(gt):
            theirs_set = set(theirs_buf)
            emitted: set[str] = set()
            for item in ours_buf:
                if item in base_set and item not in theirs_set:
                    continue
                out_lines.append(item)
                emitted.add(item)
            for item in theirs_buf:
                if item not in base_set and item not in emitted:
                    out_lines.append(item)
                    emitted.add(item)
            state = 0
            continue
        if state == 1:
            ours_buf.append(line)
        elif state == 2:
            base_set.add(line)
        elif state == 3:
            theirs_buf.append(line)
        else:
            out_lines.append(line)

    if state != 0:
        return 1
    ours_path.write_text("".join(out_lines), encoding="utf-8")
    return 0


def ensure_merge_driver(root: Path, driver_cmd: str = "localbrain sync merge-lines %O %A %B") -> None:
    if not (root / ".git").exists():
        return
    _git(root, "config", "merge.lines.name", "LocalBrain line-level 3-way merge")
    _git(root, "config", "merge.lines.driver", driver_cmd)
    attrs = root / ".gitattributes"
    if not attrs.is_file():
        attrs.write_text(GITATTRIBUTES_RULES, encoding="utf-8")


def _list_remotes(cfg: BrainConfig) -> list[tuple[str, str]]:
    if cfg.remotes:
        host = socket.gethostname().split(".")[0].lower()
        out: list[tuple[str, str]] = []
        for rem in cfg.remotes:
            url = rem.local_path if (rem.local_path and host in rem.hosts) else rem.url
            out.append((rem.name, url))
        return out
    proc = _git(cfg.root, "remote")
    names = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    remotes: list[tuple[str, str]] = []
    for name in names:
        url = _git(cfg.root, "remote", "get-url", name).stdout.strip()
        if url:
            remotes.append((name, url))
    return remotes


def _changed_files(root: Path) -> list[str]:
    proc = _git(root, "status", "--porcelain")
    paths: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        raw = line[3:].strip()
        if " -> " in raw:
            raw = raw.split(" -> ", 1)[1]
        if raw.startswith('"') and raw.endswith('"'):
            raw = raw[1:-1]
        if raw:
            paths.append(raw)
    return paths


def _resolve_unmerged_to_sidecars(root: Path, host: str) -> list[str]:
    proc = _git(root, "diff", "--name-only", "--diff-filter=U")
    unmerged = [p.strip() for p in proc.stdout.splitlines() if p.strip()]
    sidecars: list[str] = []
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    for rel in unmerged:
        ours_blob = _git(root, "show", f":2:{rel}")
        theirs_blob = _git(root, "show", f":3:{rel}")
        sidecar = f"{rel}.conflict-{host}-{stamp}"
        sidecar_path = root / sidecar
        sidecar_path.parent.mkdir(parents=True, exist_ok=True)
        if ours_blob.returncode == 0:
            sidecar_path.write_text(ours_blob.stdout, encoding="utf-8")
        if theirs_blob.returncode == 0:
            (root / rel).write_text(theirs_blob.stdout, encoding="utf-8")
        _git(root, "add", rel, sidecar)
        sidecars.append(sidecar)
    return sidecars


def sync_status(cfg: BrainConfig) -> dict:
    root = cfg.root
    if not (root / ".git").exists():
        return {"is_git": False, "branch": None, "dirty_files": [], "remotes": [], "ahead": 0, "behind": 0}
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    dirty = _changed_files(root)
    remotes = [{"name": n, "url": u} for n, u in _list_remotes(cfg)]
    ahead = 0
    behind = 0
    if remotes:
        rem_name = remotes[0]["name"]
        rev = _git(root, "rev-list", "--left-right", "--count", f"HEAD...{rem_name}/{branch}")
        if rev.returncode == 0:
            parts = rev.stdout.strip().split()
            if len(parts) == 2:
                ahead, behind = int(parts[0]), int(parts[1])
    last_commit = _git(root, "log", "-1", "--format=%h %cI %s").stdout.strip()
    return {
        "is_git": True,
        "branch": branch,
        "dirty_files": dirty,
        "remotes": remotes,
        "ahead": ahead,
        "behind": behind,
        "last_commit": last_commit,
    }


def sync_pull(cfg: BrainConfig) -> SyncResult:
    root = cfg.root
    if not (root / ".git").exists():
        return SyncResult(ok=False, mode="pull", message=f"{root} is not a git repository")
    ensure_merge_driver(root)
    remotes = _list_remotes(cfg)
    if not remotes:
        return SyncResult(ok=True, mode="pull", message="No git remotes configured; local-only mode")

    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    host = socket.gethostname().split(".")[0].lower()
    for name, _url in remotes:
        fetch = _git(root, "fetch", "--quiet", name, branch)
        if fetch.returncode != 0:
            continue
        merge = _git(root, "merge", "--no-edit", f"{name}/{branch}")
        if merge.returncode == 0:
            return SyncResult(ok=True, mode="pull", message=f"Pulled from {name}/{branch}")
        sidecars = _resolve_unmerged_to_sidecars(root, host)
        if sidecars:
            _git(root, "commit", "-m", f"sync({host}): preserve conflict sidecar(s)")
            return SyncResult(
                ok=True,
                mode="pull",
                message=f"Pulled from {name}/{branch} with {len(sidecars)} sidecar conflict file(s)",
                conflicts=tuple(sidecars),
            )
        _git(root, "merge", "--abort")
        return SyncResult(ok=False, mode="pull", message=f"Merge failed from {name}/{branch}: {merge.stderr.strip()}")

    return SyncResult(
        ok=False,
        mode="pull",
        message="No reachable git remote",
        failed_remotes=tuple(n for n, _ in remotes),
    )


def sync_push(cfg: BrainConfig, *, message: str | None = None, dry_run: bool = False) -> SyncResult:
    root = cfg.root
    if not (root / ".git").exists():
        return SyncResult(ok=False, mode="push", message=f"{root} is not a git repository")
    ensure_merge_driver(root)
    host = socket.gethostname().split(".")[0].lower()

    changed = _changed_files(root)
    # Mandatory secret guard before commit or push
    findings: list[SecretFinding] = scan_paths(root, changed, gitleaks_bin=cfg.gitleaks_bin)
    if findings:
        return SyncResult(
            ok=False,
            mode="push",
            message=f"Blocked by secret guard: {len(findings)} finding(s). Remove secrets before syncing.",
            secret_findings=tuple(asdict(f) for f in findings),
        )

    committed = False
    if changed and not dry_run:
        _git(root, "add", "-A")
        commit_msg = message or f"brain({host}): sync {len(changed)} file(s)"
        cproc = _git(root, "commit", "-m", commit_msg)
        committed = cproc.returncode == 0

    remotes = _list_remotes(cfg)
    if not remotes:
        return SyncResult(
            ok=True,
            mode="push",
            message="Committed locally (no remotes configured)" if committed else "Clean working tree (no remotes)",
            committed=committed,
        )

    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    pushed: list[str] = []
    failed: list[str] = []
    conflicts: list[str] = []

    for name, _url in remotes:
        fetch = _git(root, "fetch", "--quiet", name, branch)
        if fetch.returncode == 0:
            merge = _git(root, "merge", "--no-edit", f"{name}/{branch}")
            if merge.returncode != 0:
                sidecars = _resolve_unmerged_to_sidecars(root, host)
                if sidecars:
                    conflicts.extend(sidecars)
                    _git(root, "commit", "-m", f"sync({host}): preserve conflict sidecar(s)")
                else:
                    _git(root, "merge", "--abort")
                    failed.append(name)
                    continue
        if dry_run:
            pushed.append(f"{name}(dry-run)")
            continue
        pproc = _git(root, "push", name, f"HEAD:{branch}")
        if pproc.returncode == 0:
            pushed.append(name)
        else:
            failed.append(name)

    ok = len(pushed) > 0 or not remotes
    summary = f"Synced via {', '.join(pushed)}" if pushed else "Failed to push to any remote"
    if failed and pushed:
        summary += f" (fallback: {', '.join(failed)} unreachable)"
    return SyncResult(
        ok=ok,
        mode="push",
        message=summary,
        committed=committed,
        pushed_remotes=tuple(pushed),
        failed_remotes=tuple(failed),
        conflicts=tuple(conflicts),
    )


def init_bare_remote(source_root: Path, bare_path: Path) -> Path:
    bare_path = bare_path.expanduser().resolve()
    if bare_path.exists():
        return bare_path
    with tempfile.TemporaryDirectory(prefix="localbrain-bare-") as tmpdir:
        tmp = Path(tmpdir) / "repo.git"
        subprocess.run(["git", "clone", "--quiet", "--bare", str(source_root), str(tmp)], check=True)
        subprocess.run(["git", "-C", str(tmp), "remote", "remove", "origin"], check=False, capture_output=True)
        subprocess.run(["git", "-C", str(tmp), "config", "receive.denyNonFastForwards", "true"], check=True)
        subprocess.run(["git", "-C", str(tmp), "config", "receive.denyDeletes", "true"], check=True)
        bare_path.parent.mkdir(parents=True, exist_ok=True)
        os.rename(tmp, bare_path)
    return bare_path
