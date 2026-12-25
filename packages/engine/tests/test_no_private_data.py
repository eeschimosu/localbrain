"""Open-source repository hygiene guard.

Ensures no private IP addresses, personal home directory paths, Cloudflare
account/zone IDs, or non-placeholder personal email addresses leak into
tracked source, documentation, or config files.

Optional local check: set `LOCALBRAIN_PRIVACY_DENYLIST` to a comma-separated
list of extra case-insensitive terms during pre-release sweeps without storing
private strings inside the repository.
"""

from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "node_modules",
    "dist",
    ".astro",
    ".cloudflare",
    ".wrangler",
    "__pycache__",
    ".venv",
    "test-results",
    "playwright-report",
}
SKIP_FILES = {
    "pnpm-lock.yaml",
    "test_no_private_data.py",
}
TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".astro",
    ".md",
    ".json",
    ".jsonc",
    ".toml",
    ".yml",
    ".yaml",
    ".nix",
    ".rb",
    ".swift",
    ".css",
    ".html",
    ".svg",
    ".txt",
}

PRIVATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "tailscale-cgnat-ip",
        re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"),
    ),
    (
        "rfc1918-192-168-ip",
        re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"),
    ),
    (
        "rfc1918-10-ip",
        re.compile(r"(?<![0-9.])10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
    ),
    (
        "personal-home-path",
        re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+/"),
    ),
    (
        "cloudflare-id-literal",
        re.compile(r"""(?i)\b(?:account_id|zone_id)\s*[:=]\s*["']?[0-9a-f]{32}["']?"""),
    ),
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.invalid",
    "users.noreply.github.com",
    "noreply.github.com",
    "localbrain.dev",
}
# The public contact on the site's privacy and terms pages. No other address on that domain is allowed.
ALLOWED_EMAILS = {"privacy@iglustar.io", "support@iglustar.io"}


class TestNoPrivateData(unittest.TestCase):
    def test_repo_passes_open_source_hygiene_guard(self) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        extra_terms = [
            term.strip().lower()
            for term in os.environ.get("LOCALBRAIN_PRIVACY_DENYLIST", "").split(",")
            if term.strip()
        ]
        hits: list[str] = []

        for path in repo_root.rglob("*"):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if not path.is_file() or path.name in SKIP_FILES:
                continue
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = path.relative_to(repo_root).as_posix()

            for label, pattern in PRIVATE_PATTERNS:
                match = pattern.search(content)
                if match:
                    hits.append(f"{rel}: matched {label} ({match.group(0)})")

            for match in EMAIL_RE.finditer(content):
                domain = match.group(1).lower()
                if domain not in ALLOWED_EMAIL_DOMAINS and match.group(0).lower() not in ALLOWED_EMAILS:
                    hits.append(f"{rel}: non-placeholder email domain ({domain})")

            if extra_terms:
                lowered = content.lower()
                for term in extra_terms:
                    if term in lowered:
                        hits.append(f"{rel}: matched denylist term")

        self.assertEqual(
            hits,
            [],
            "Private or workstation-specific data detected in open-source repo:\n" + "\n".join(hits),
        )


if __name__ == "__main__":
    unittest.main()
