"""Defense-in-depth secret scanning: built-in regex rules + gitleaks CLI."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("openai-key", re.compile(r"\bsk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{20,}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("stripe-key", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{20,}\b")),
    ("webhook-secret", re.compile(r"\bwhsec_[A-Za-z0-9]{20,}\b")),
    ("onepassword-sa", re.compile(r"\bops_[A-Za-z0-9_-]{40,}\b")),
    ("jwt-token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    (
        "generic-secret-assignment",
        re.compile(
            r"(?i)\b(?:password|passwd|api[_-]?key|secret[_-]?key|access[_-]?token|private[_-]?token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-./+]{12,}['\"]?"
        ),
    ),
)

GITLEAKS_BYPASS_RE = re.compile(r"gitleaks:allow", re.IGNORECASE)


@dataclass(frozen=True)
class SecretFinding:
    rule: str
    path: str
    line: int
    engine: str
    snippet: str


def _redact(match_text: str) -> str:
    if len(match_text) <= 8:
        return "***"
    return f"{match_text[:4]}...{match_text[-2:]}"


def resolve_gitleaks(explicit: str | None = None) -> str | None:
    if explicit and Path(explicit).is_file():
        return explicit
    return shutil.which("gitleaks")


def scan_text(text: str, *, path: str = "<input>", gitleaks_bin: str | None = None, config_path: Path | None = None) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    lines = text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        if GITLEAKS_BYPASS_RE.search(line):
            findings.append(
                SecretFinding(
                    rule="gitleaks-allow-bypass",
                    path=path,
                    line=lineno,
                    engine="builtin",
                    snippet="gitleaks:allow marker rejected",
                )
            )
        for rule_name, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(line):
                findings.append(
                    SecretFinding(
                        rule=rule_name,
                        path=path,
                        line=lineno,
                        engine="builtin",
                        snippet=_redact(match.group(0)),
                    )
                )

    gl = resolve_gitleaks(gitleaks_bin)
    if gl and not findings:
        with tempfile.TemporaryDirectory(prefix="localbrain-scan-") as tmpdir:
            tmp_file = Path(tmpdir) / "candidate.md"
            tmp_file.write_text(text, encoding="utf-8")
            findings.extend(_run_gitleaks_dir(gl, Path(tmpdir), config_path=config_path, display_path=path))

    return findings


def _run_gitleaks_dir(
    gl_bin: str,
    target_dir: Path,
    *,
    config_path: Path | None = None,
    display_path: str | None = None,
) -> list[SecretFinding]:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as report_file:
        report_path = Path(report_file.name)
    try:
        cmd = [
            gl_bin,
            "dir",
            str(target_dir),
            "--no-banner",
            "--report-format",
            "json",
            "--report-path",
            str(report_path),
            "--exit-code",
            "1",
        ]
        if config_path and config_path.is_file():
            cmd.extend(["--config", str(config_path)])
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode == 0 or not report_path.is_file():
            return []
        raw = report_path.read_text(encoding="utf-8").strip()
        if not raw:
            return []
        items = json.loads(raw)
        out: list[SecretFinding] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            out.append(
                SecretFinding(
                    rule=str(item.get("RuleID", "gitleaks")),
                    path=display_path or str(item.get("File", "")),
                    line=int(item.get("StartLine", 1)),
                    engine="gitleaks",
                    snippet=_redact(str(item.get("Secret", "redacted"))),
                )
            )
        return out
    except (OSError, ValueError):
        return []
    finally:
        report_path.unlink(missing_ok=True)


def scan_paths(
    root: Path,
    rel_paths: list[str],
    *,
    gitleaks_bin: str | None = None,
) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    config_path = root / ".gitleaks.toml"
    for rel in rel_paths:
        full = root / rel
        if not full.is_file():
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        findings.extend(
            scan_text(
                text,
                path=rel,
                gitleaks_bin=gitleaks_bin,
                config_path=config_path if config_path.is_file() else None,
            )
        )
    return findings
