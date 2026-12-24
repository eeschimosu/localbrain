"""Configuration loader for brain.toml with zero hardcoded owner values."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


def _strip_rel_prefix(raw: str) -> str:
    norm = raw.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")

DEFAULT_SKIP_PATTERNS = (
    ".git/**",
    ".obsidian/**",
    "node_modules/**",
    "inbox/**",
    "memory/archive/**",
    "*.conflict-*",
)


@dataclass(frozen=True)
class RemoteConfig:
    name: str
    url: str
    local_path: str | None = None
    hosts: tuple[str, ...] = ()
    readonly: bool = False


@dataclass(frozen=True)
class BrainConfig:
    root: Path
    name: str = "My LocalBrain"
    index_path: Path = field(default_factory=lambda: Path())
    socket_path: Path = field(default_factory=lambda: Path())
    embed_backend: str = "auto"  # auto | onnx | hashed | none
    onnx_model_dir: Path | None = None
    skip_patterns: tuple[str, ...] = DEFAULT_SKIP_PATTERNS
    hidden_thin_dirs: tuple[str, ...] = ("private", "raw", "ledger")
    max_leases_per_owner: int = 3
    lease_ttl_minutes: int = 60
    eval_file: Path | None = None
    remotes: tuple[RemoteConfig, ...] = ()
    gitleaks_bin: str | None = None

    def should_skip(self, rel_path: str) -> bool:
        norm = _strip_rel_prefix(rel_path)
        parts = [p for p in norm.split("/") if p]
        if any(part.startswith(".") and part not in (".", "..") for part in parts):
            return True
        for pat in self.skip_patterns:
            if fnmatch.fnmatch(norm, pat):
                return True
            if pat.endswith("/**"):
                prefix = pat[:-3].rstrip("/")
                if norm == prefix or norm.startswith(prefix + "/"):
                    return True
        return False


def _default_cache_dir(root: Path) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "localbrain"
    digest = hashlib.sha256(str(root.resolve()).encode("utf-8")).hexdigest()[:12]
    return base / digest


def find_brain_root(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env_root = os.environ.get("LOCALBRAIN_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "brain.toml").is_file():
            return candidate
    return (Path.home() / "brain").resolve()


def load_config(root: str | Path | None = None) -> BrainConfig:
    brain_root = find_brain_root(root)
    toml_path = brain_root / "brain.toml"
    raw: dict = {}
    if toml_path.is_file():
        with toml_path.open("rb") as fh:
            raw = tomllib.load(fh)

    brain_sec = raw.get("brain", {})
    index_sec = raw.get("index", {})
    mcp_sec = raw.get("mcp", {})
    tasks_sec = raw.get("tasks", {})
    eval_sec = raw.get("eval", {})
    sync_sec = raw.get("sync", {})

    cache_dir = _default_cache_dir(brain_root)
    env_index = os.environ.get("LOCALBRAIN_INDEX")
    if env_index:
        index_path = Path(env_index).expanduser().resolve()
    elif index_sec.get("db"):
        index_path = Path(str(index_sec["db"])).expanduser()
        if not index_path.is_absolute():
            index_path = (cache_dir / index_path).resolve()
    else:
        index_path = (cache_dir / "index.db").resolve()

    env_sock = os.environ.get("LOCALBRAIN_EMBED_SOCK")
    if env_sock:
        socket_path = Path(env_sock).expanduser().resolve()
    else:
        socket_path = (index_path.parent / "embed.sock").resolve()

    extra_skip = tuple(str(x) for x in index_sec.get("skip", []))
    skip_patterns = DEFAULT_SKIP_PATTERNS + extra_skip

    onnx_dir_val = os.environ.get("LOCALBRAIN_ONNX_MODEL_DIR") or index_sec.get("onnx_model_dir")
    onnx_dir = Path(str(onnx_dir_val)).expanduser().resolve() if onnx_dir_val else None

    eval_file_val = eval_sec.get("file")
    if eval_file_val:
        eval_file = Path(str(eval_file_val)).expanduser()
        if not eval_file.is_absolute():
            eval_file = (brain_root / eval_file).resolve()
    else:
        default_eval = brain_root / "eval" / "recall.json"
        eval_file = default_eval if default_eval.is_file() else None

    remotes: list[RemoteConfig] = []
    for item in sync_sec.get("remotes", []):
        if isinstance(item, dict) and item.get("name") and item.get("url"):
            remotes.append(
                RemoteConfig(
                    name=str(item["name"]),
                    url=str(item["url"]),
                    local_path=str(item["local_path"]) if item.get("local_path") else None,
                    hosts=tuple(str(h).lower() for h in item.get("hosts", [])),
                    readonly=bool(item.get("readonly", False)),
                )
            )

    hidden = tuple(
        unicodedata.normalize("NFC", str(x).strip().strip("/")).casefold()
        for x in mcp_sec.get("hidden_thin_dirs", ("private", "raw", "ledger"))
        if str(x).strip().strip("/")
    )

    return BrainConfig(
        root=brain_root,
        name=str(brain_sec.get("name", brain_root.name or "LocalBrain")),
        index_path=index_path,
        socket_path=socket_path,
        embed_backend=str(os.environ.get("LOCALBRAIN_EMBED_BACKEND") or index_sec.get("embed_backend", "auto")),
        onnx_model_dir=onnx_dir,
        skip_patterns=skip_patterns,
        hidden_thin_dirs=hidden,
        max_leases_per_owner=int(tasks_sec.get("max_leases_per_owner", 3)),
        lease_ttl_minutes=int(tasks_sec.get("lease_ttl_minutes", 60)),
        eval_file=eval_file,
        remotes=tuple(remotes),
        gitleaks_bin=os.environ.get("LOCALBRAIN_GITLEAKS") or sync_sec.get("gitleaks_bin"),
    )
