"""Conflict-free multi-remote git sync with merge=lines 3-way driver and pre-push secret guard."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .config import BrainConfig
from .secrets import SecretFinding, scan_blobs, scan_paths

GITATTRIBUTES_RULES = """\
# LocalBrain conflict-free merge rules (installed by `localbrain sync`)
MEMORY.md merge=lines
memory/MEMORY.md merge=lines
memory/tasks/*.md merge=lines
memory/gaps/*.log merge=union
inbox/*.md merge=union
"""

URL_USERINFO_RE = re.compile(r"(^[a-zA-Z][a-zA-Z0-9+.-]*://)([^/@\s]+)@")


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


def sanitize_remote_url(url: str) -> str:
    """Strip embedded userinfo/credentials from remote URLs before returning in status/health."""
    if not url:
        return url
    try:
        parsed = urlsplit(url)
        if parsed.scheme and parsed.netloc and "@" in parsed.netloc:
            hostpart = parsed.netloc.rsplit("@", 1)[1]
            return urlunsplit((parsed.scheme, f"***@{hostpart}", parsed.path, parsed.query, parsed.fragment))
    except ValueError:
        pass
    return URL_USERINFO_RE.sub(r"\1***@", url)


def _git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def _git_bytes(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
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


def _list_remotes(cfg: BrainConfig) -> list[tuple[str, str, bool]]:
    if cfg.remotes:
        host = socket.gethostname().split(".")[0].lower()
        out: list[tuple[str, str, bool]] = []
        for rem in cfg.remotes:
            url = rem.local_path if (rem.local_path and host in rem.hosts) else rem.url
            out.append((rem.name, url, rem.readonly))
        return out
    proc = _git(cfg.root, "remote")
    names = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    remotes: list[tuple[str, str, bool]] = []
    for name in names:
        url = _git(cfg.root, "remote", "get-url", name).stdout.strip()
        if url:
            remotes.append((name, url, False))
    return remotes


def _changed_entries(root: Path) -> list[tuple[str, str]]:
    """Parse `git status --porcelain=v1 -z -uall` safely for all filenames including UTF-8 & untracked dirs."""
    proc = _git_bytes(root, "status", "--porcelain=v1", "-z", "-uall")
    if proc.returncode != 0:
        return []
    tokens = proc.stdout.split(b"\x00")
    entries: list[tuple[str, str]] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        i += 1
        if len(tok) < 4:
            continue
        status = tok[:2].decode("ascii", errors="replace")
        path_bytes = tok[3:]
        # In porcelain -z, R/C records are followed by the original path as the next NUL token.
        if status[0] in ("R", "C") or status[1] in ("R", "C"):
            if i < len(tokens):
                i += 1
        path = path_bytes.decode("utf-8", errors="surrogateescape")
        if path:
            entries.append((status, path))
    return entries


def _changed_files(root: Path) -> list[str]:
    return [path for _status, path in _changed_entries(root)]


def _is_deleted_status(status: str) -> bool:
    return status in (" D", "D ", "DD")


def _scan_staged_blobs(root: Path, *, gitleaks_bin: str | None = None) -> list[SecretFinding]:
    proc = _git_bytes(root, "diff", "--cached", "--name-status", "-z")
    if proc.returncode != 0:
        return [
            SecretFinding(
                rule="git-scan-error",
                path="<index>",
                line=1,
                engine="builtin",
                snippet="failed to enumerate staged blobs",
            )
        ]
    tokens = proc.stdout.split(b"\x00")
    blobs: list[tuple[str, bytes]] = []
    findings: list[SecretFinding] = []
    i = 0
    while i < len(tokens):
        st_b = tokens[i]
        i += 1
        if not st_b:
            continue
        st = st_b.decode("ascii", errors="replace")
        if st.startswith(("R", "C")):
            if i + 1 >= len(tokens):
                break
            _old_path = tokens[i]
            path = tokens[i + 1].decode("utf-8", errors="surrogateescape")
            i += 2
        else:
            if i >= len(tokens):
                break
            path = tokens[i].decode("utf-8", errors="surrogateescape")
            i += 1
        if st.startswith("D"):
            continue
        blob_proc = _git_bytes(root, "show", f":{path}")
        if blob_proc.returncode != 0:
            findings.append(
                SecretFinding(
                    rule="unreadable-path",
                    path=path,
                    line=1,
                    engine="builtin",
                    snippet="staged blob could not be read for secret scanning",
                )
            )
            continue
        blobs.append((path, blob_proc.stdout))

    config_path = root / ".gitleaks.toml"
    findings.extend(scan_blobs(blobs, config_path=config_path, gitleaks_bin=gitleaks_bin))
    return findings


def _scan_outgoing_commits(
    root: Path,
    remote_ref: str | None,
    *,
    gitleaks_bin: str | None = None,
) -> list[SecretFinding]:
    """Scan every blob introduced in outgoing commits before pushing to a remote."""
    rev_spec = f"{remote_ref}..HEAD" if remote_ref else "HEAD"
    rev_proc = _git(root, "rev-list", rev_spec)
    if rev_proc.returncode != 0:
        # Fallback to scanning HEAD if remote ref doesn't exist yet
        rev_proc = _git(root, "rev-list", "HEAD")
        if rev_proc.returncode != 0:
            return []
    commits = [c.strip() for c in rev_proc.stdout.splitlines() if c.strip()]
    if not commits:
        return []

    findings: list[SecretFinding] = []
    blobs: list[tuple[str, bytes]] = []
    seen_blob_ids: set[str] = set()

    for commit in commits:
        dt = _git_bytes(root, "diff-tree", "--root", "--no-commit-id", "--name-status", "-r", "-z", commit)
        if dt.returncode != 0:
            findings.append(
                SecretFinding(
                    rule="git-scan-error",
                    path=commit[:12],
                    line=1,
                    engine="builtin",
                    snippet="failed to enumerate commit files for pre-push scan",
                )
            )
            continue
        tokens = dt.stdout.split(b"\x00")
        i = 0
        while i < len(tokens):
            st_b = tokens[i]
            i += 1
            if not st_b:
                continue
            st = st_b.decode("ascii", errors="replace")
            if st.startswith(("R", "C")):
                if i + 1 >= len(tokens):
                    break
                path = tokens[i + 1].decode("utf-8", errors="surrogateescape")
                i += 2
            else:
                if i >= len(tokens):
                    break
                path = tokens[i].decode("utf-8", errors="surrogateescape")
                i += 1
            if st.startswith("D"):
                continue
            oid_proc = _git(root, "rev-parse", f"{commit}:{path}")
            if oid_proc.returncode != 0:
                continue
            oid = oid_proc.stdout.strip()
            if oid in seen_blob_ids:
                continue
            seen_blob_ids.add(oid)
            blob_proc = _git_bytes(root, "cat-file", "blob", oid)
            if blob_proc.returncode != 0:
                findings.append(
                    SecretFinding(
                        rule="unreadable-path",
                        path=f"{commit[:8]}:{path}",
                        line=1,
                        engine="builtin",
                        snippet="commit blob could not be read for pre-push scan",
                    )
                )
                continue
            blobs.append((path, blob_proc.stdout))

    config_path = root / ".gitleaks.toml"
    findings.extend(scan_blobs(blobs, config_path=config_path, gitleaks_bin=gitleaks_bin))
    return findings


def _resolve_unmerged_to_sidecars(root: Path, host: str) -> tuple[bool, list[str], str]:
    proc = _git_bytes(root, "diff", "--name-only", "--diff-filter=U", "-z")
    unmerged = [p.decode("utf-8", errors="surrogateescape") for p in proc.stdout.split(b"\x00") if p]
    if not unmerged:
        return False, [], "no unmerged paths"

    sidecars: list[str] = []
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    for rel in unmerged:
        ours_blob = _git_bytes(root, "show", f":2:{rel}")
        theirs_blob = _git_bytes(root, "show", f":3:{rel}")
        has_ours = ours_blob.returncode == 0
        has_theirs = theirs_blob.returncode == 0

        to_add: list[str] = []
        if has_ours:
            sidecar = f"{rel}.conflict-{host}-{stamp}"
            sidecar_path = root / sidecar
            sidecar_path.parent.mkdir(parents=True, exist_ok=True)
            sidecar_path.write_bytes(ours_blob.stdout)
            to_add.append(sidecar)
            sidecars.append(sidecar)

        target_path = root / rel
        if has_theirs:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(theirs_blob.stdout)
            to_add.append(rel)
        else:
            rm_proc = _git(root, "rm", "-f", "--ignore-unmatch", "--", rel)
            if rm_proc.returncode != 0:
                return False, sidecars, rm_proc.stderr.strip() or f"git rm failed for {rel}"

        if to_add:
            add_proc = _git(root, "add", "--", *to_add)
            if add_proc.returncode != 0:
                return False, sidecars, add_proc.stderr.strip() or f"git add failed for {to_add}"

    return True, sidecars, ""


def _remote_target(root: Path, name: str, url: str) -> str:
    """Use configured git remote name if its URL matches; otherwise use the explicit URL from brain.toml."""
    existing = _git(root, "remote", "get-url", name)
    if existing.returncode == 0 and existing.stdout.strip() == url:
        return name
    return url


def _fetch_remote_ref(root: Path, name: str, url: str, branch: str) -> tuple[bool, str | None]:
    target = _remote_target(root, name, url)
    refspec = f"refs/heads/{branch}:refs/remotes/{name}/{branch}"
    fetch = _git(root, "fetch", "--quiet", target, refspec)
    if fetch.returncode != 0:
        # Remote might not have branch yet; check bare reachability
        ls_proc = _git(root, "ls-remote", "--heads", target, branch)
        if ls_proc.returncode == 0 and not ls_proc.stdout.strip():
            return True, None
        return False, None
    return True, f"refs/remotes/{name}/{branch}"


def sync_status(cfg: BrainConfig) -> dict:
    root = cfg.root
    if not (root / ".git").exists():
        return {"is_git": False, "branch": None, "dirty_files": [], "remotes": [], "ahead": 0, "behind": 0}
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
    dirty = _changed_files(root)
    remotes = [
        {"name": n, "url": sanitize_remote_url(u), "readonly": ro}
        for n, u, ro in _list_remotes(cfg)
    ]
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
    for name, url, _ro in remotes:
        ok_fetch, remote_ref = _fetch_remote_ref(root, name, url, branch)
        if not ok_fetch:
            continue
        if not remote_ref:
            return SyncResult(ok=True, mode="pull", message=f"Remote {name} has no branch {branch} yet")
        merge = _git(root, "merge", "--no-edit", remote_ref)
        if merge.returncode == 0:
            return SyncResult(ok=True, mode="pull", message=f"Pulled from {name}/{branch}")
        resolved, sidecars, err_msg = _resolve_unmerged_to_sidecars(root, host)
        if resolved:
            cproc = _git(root, "commit", "-m", f"sync({host}): preserve conflict sidecar(s)")
            if cproc.returncode != 0:
                _git(root, "merge", "--abort")
                return SyncResult(
                    ok=False,
                    mode="pull",
                    message=f"Conflict resolution commit failed: {cproc.stderr.strip() or cproc.stdout.strip()}",
                )
            return SyncResult(
                ok=True,
                mode="pull",
                message=f"Pulled from {name}/{branch} with {len(sidecars)} sidecar conflict file(s)",
                conflicts=tuple(sidecars),
            )
        _git(root, "merge", "--abort")
        return SyncResult(
            ok=False,
            mode="pull",
            message=f"Merge failed from {name}/{branch}: {err_msg or merge.stderr.strip()}",
        )

    return SyncResult(
        ok=False,
        mode="pull",
        message="No reachable git remote",
        failed_remotes=tuple(n for n, _, _ in remotes),
    )


def sync_push(cfg: BrainConfig, *, message: str | None = None, dry_run: bool = False) -> SyncResult:
    root = cfg.root
    if not (root / ".git").exists():
        return SyncResult(ok=False, mode="push", message=f"{root} is not a git repository")
    ensure_merge_driver(root)
    host = socket.gethostname().split(".")[0].lower()

    entries = _changed_entries(root)
    non_deleted = [path for status, path in entries if not _is_deleted_status(status)]

    # 1. Pre-stage secret scan of all non-deleted changed/untracked files
    findings: list[SecretFinding] = scan_paths(root, non_deleted, gitleaks_bin=cfg.gitleaks_bin)
    if findings:
        return SyncResult(
            ok=False,
            mode="push",
            message=f"Blocked by secret guard: {len(findings)} finding(s). Remove secrets before syncing.",
            secret_findings=tuple(asdict(f) for f in findings),
        )

    remotes = _list_remotes(cfg)
    writable_remotes = [(n, u) for n, u, ro in remotes if not ro]
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"

    if dry_run:
        # Never commit or merge during --dry-run; scan outgoing commits and verify remote reachability
        pushed_dry: list[str] = []
        failed_dry: list[str] = []
        for name, url in writable_remotes:
            ok_fetch, remote_ref = _fetch_remote_ref(root, name, url, branch)
            out_findings = _scan_outgoing_commits(root, remote_ref, gitleaks_bin=cfg.gitleaks_bin)
            if out_findings:
                return SyncResult(
                    ok=False,
                    mode="push",
                    message=f"Blocked by secret guard in outgoing commits: {len(out_findings)} finding(s).",
                    secret_findings=tuple(asdict(f) for f in out_findings),
                )
            if ok_fetch:
                pushed_dry.append(f"{name}(dry-run)")
            else:
                failed_dry.append(name)
        if not writable_remotes:
            return SyncResult(
                ok=True,
                mode="push",
                message="Dry-run passed (no writable remotes configured)",
            )
        return SyncResult(
            ok=len(pushed_dry) > 0,
            mode="push",
            message=f"Dry-run passed via {', '.join(pushed_dry)}" if pushed_dry else "Dry-run: no writable remote reachable",
            pushed_remotes=tuple(pushed_dry),
            failed_remotes=tuple(failed_dry),
        )

    committed = False
    if entries:
        add_proc = _git(root, "add", "-A")
        if add_proc.returncode != 0:
            return SyncResult(
                ok=False,
                mode="push",
                message=f"Failed to stage changes: {add_proc.stderr.strip()}",
            )
        # 2. Scan exact staged blobs to eliminate TOCTOU window between scan and add
        staged_findings = _scan_staged_blobs(root, gitleaks_bin=cfg.gitleaks_bin)
        if staged_findings:
            _git(root, "reset", "-q")
            return SyncResult(
                ok=False,
                mode="push",
                message=f"Blocked by secret guard on staged blobs: {len(staged_findings)} finding(s).",
                secret_findings=tuple(asdict(f) for f in staged_findings),
            )
        commit_msg = message or f"brain({host}): sync {len(entries)} file(s)"
        cproc = _git(root, "commit", "-m", commit_msg)
        if cproc.returncode != 0:
            return SyncResult(
                ok=False,
                mode="push",
                message=f"Git commit failed: {cproc.stderr.strip() or cproc.stdout.strip()}",
                committed=False,
            )
        committed = True

    if not writable_remotes:
        return SyncResult(
            ok=True,
            mode="push",
            message="Committed locally (no writable remotes configured)" if committed else "Clean working tree (no writable remotes)",
            committed=committed,
        )

    pushed: list[str] = []
    failed: list[str] = []
    conflicts: list[str] = []

    for name, url in writable_remotes:
        ok_fetch, remote_ref = _fetch_remote_ref(root, name, url, branch)
        if ok_fetch and remote_ref:
            merge = _git(root, "merge", "--no-edit", remote_ref)
            if merge.returncode != 0:
                resolved, sidecars, _err = _resolve_unmerged_to_sidecars(root, host)
                if resolved:
                    cproc = _git(root, "commit", "-m", f"sync({host}): preserve conflict sidecar(s)")
                    if cproc.returncode != 0:
                        _git(root, "merge", "--abort")
                        failed.append(name)
                        continue
                    conflicts.extend(sidecars)
                else:
                    _git(root, "merge", "--abort")
                    failed.append(name)
                    continue

        # 3. Mandatory pre-push scan of every blob in outgoing commits (blocks already-committed secrets!)
        out_findings = _scan_outgoing_commits(root, remote_ref, gitleaks_bin=cfg.gitleaks_bin)
        if out_findings:
            return SyncResult(
                ok=False,
                mode="push",
                message=f"Blocked by pre-push secret guard: {len(out_findings)} finding(s) in outgoing commits.",
                committed=committed,
                pushed_remotes=tuple(pushed),
                failed_remotes=tuple(failed),
                conflicts=tuple(conflicts),
                secret_findings=tuple(asdict(f) for f in out_findings),
            )

        target = _remote_target(root, name, url)
        pproc = _git(root, "push", target, f"HEAD:{branch}")
        if pproc.returncode == 0:
            pushed.append(name)
        else:
            failed.append(name)

    ok = len(pushed) > 0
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
