#!/usr/bin/env python3
"""Record the landing page's notebook material from real tools, never by hand.

Writes apps/web/src/data/vaultHistory.json with:
- notes: verbatim text of every indexed sample note (packages/engine init_brain.SAMPLE_DOCS)
- supersession: `git show` of a real commit in which ADR-002 supersedes ADR-001
- merge: input and output of the real merge=lines driver on a small MEMORY.md
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from localbrain.init_brain import SAMPLE_DOCS
from localbrain.sync import merge_lines_files

ADR_OLD = "wiki/decisions/adr-001-cloud-vector-db.md"
ADR_NEW = "wiki/decisions/adr-002-local-sqlite-hybrid.md"

MERGE_BASE = """\
# Working memory
- Memory lives in the hosted vector DB
- Node 22 on every machine
"""
MERGE_OURS = """\
# Working memory
- Node 22 on every machine
- Memory lives in ~/brain, plain Markdown
"""
MERGE_THEIRS = """\
# Working memory
- Memory lives in the hosted vector DB
- Node 22 on every machine
- Benchmark gate: p95 under 50 ms
"""


def git(root: Path, *args: str, date: str | None = None) -> str:
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": "macbook",
        "GIT_AUTHOR_EMAIL": "macbook@example.invalid",
        "GIT_COMMITTER_NAME": "macbook",
        "GIT_COMMITTER_EMAIL": "macbook@example.invalid",
    }
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{date}T09:30:00Z"
    return subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True, text=True).stdout


def adr_old_before_supersession() -> str:
    """ADR-001 as it stood while it was still the live decision."""
    lines = SAMPLE_DOCS[ADR_OLD].splitlines(keepends=True)
    kept = [
        line.replace("status: superseded", "status: active")
        for line in lines
        if not line.startswith(("superseded_by:", "Superseded on"))
    ]
    return "".join(kept).rstrip("\n") + "\n"


def record_supersession(root: Path) -> dict:
    git(root, "init", "-q", "-b", "main")
    old, new = root / ADR_OLD, root / ADR_NEW
    old.parent.mkdir(parents=True)
    old.write_text(adr_old_before_supersession(), encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "brain(macbook): sync 1 file(s)", date="2026-08-14")

    old.write_text(SAMPLE_DOCS[ADR_OLD], encoding="utf-8")
    new.write_text(SAMPLE_DOCS[ADR_NEW], encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "brain(macbook): sync 2 file(s)", date="2026-10-02")
    sha, date, subject = git(root, "log", "-1", "--format=%h%n%cs%n%s").splitlines()
    return {
        "sha": sha,
        "date": date,
        "subject": subject,
        "diff_old": git(root, "show", "--format=", "-U1", "HEAD", "--", ADR_OLD).splitlines(),
        "stat": git(root, "show", "--format=", "--numstat", "HEAD").splitlines(),
    }


def record_merge(root: Path) -> dict:
    base, ours, theirs = root / "base", root / "ours", root / "theirs"
    base.write_text(MERGE_BASE, encoding="utf-8")
    ours.write_text(MERGE_OURS, encoding="utf-8")
    theirs.write_text(MERGE_THEIRS, encoding="utf-8")
    code = merge_lines_files(base, ours, theirs)
    if code != 0:
        raise SystemExit(f"merge driver returned {code}")
    return {
        "base": MERGE_BASE.splitlines(),
        "ours": MERGE_OURS.splitlines(),
        "theirs": MERGE_THEIRS.splitlines(),
        "merged": ours.read_text(encoding="utf-8").splitlines(),
    }


def main() -> None:
    out_file = Path(__file__).resolve().parents[1] / "apps/web/src/data/vaultHistory.json"
    with tempfile.TemporaryDirectory(prefix="lb-hist-") as a, tempfile.TemporaryDirectory(prefix="lb-merge-") as b:
        payload = {
            "recorded_by": "scripts/generate-vault-history.py",
            "notes": {rel: text for rel, text in SAMPLE_DOCS.items() if not rel.startswith("inbox/")},
            "supersession": record_supersession(Path(a)),
            "merge": record_merge(Path(b)),
        }
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(payload['notes'])} notes, 1 commit and 1 merge to {out_file}")


if __name__ == "__main__":
    main()
