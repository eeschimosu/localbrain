"""Markdown frontmatter, wikilink, supersession metadata, and chunk parser."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

WIKILINK_RE = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|[^\]\n]*)?\]\]")
HEADING_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
FM_DELIM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", re.DOTALL)


@dataclass(frozen=True)
class ParsedDoc:
    rel_path: str
    scope: str
    name: str
    title: str
    description: str
    body: str
    body_start_line: int
    doc_type: str
    status: str
    updated: str
    as_of: str
    valid_from: str
    superseded_by: str
    provenance: str
    tags: tuple[str, ...]
    links: tuple[str, ...]
    version: str
    frontmatter: dict[str, str]


def infer_scope(rel_path: str) -> str:
    norm = rel_path.replace("\\", "/").lstrip("./")
    if norm.startswith("memory/tasks/"):
        return "tasks"
    if norm.startswith("memory/gaps/"):
        return "gaps"
    if norm.startswith("memory/"):
        return "memory"
    if norm.startswith("wiki/"):
        return "wiki"
    if norm.startswith("inbox/"):
        return "inbox"
    if norm.startswith("handbook/") or norm.startswith("docs/"):
        return "wiki"
    return "notes"


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1].strip()
    return val


def parse_frontmatter(text: str) -> tuple[dict[str, str], str, int]:
    match = FM_DELIM_RE.match(text)
    if not match:
        return {}, text, 1

    fm_block = match.group(1)
    body = text[match.end() :]
    body_start_line = text[: match.end()].count("\n") + 1
    meta: dict[str, str] = {}
    current_list_key: str | None = None
    list_acc: list[str] = []

    def flush_list() -> None:
        nonlocal current_list_key, list_acc
        if current_list_key is not None:
            meta[current_list_key] = ", ".join(list_acc)
        current_list_key = None
        list_acc = []

    for raw_line in fm_block.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            list_acc.append(_strip_quotes(stripped[2:]))
            continue
        flush_list()
        if ":" not in raw_line:
            continue
        key, _, rest = raw_line.partition(":")
        key = key.strip().lower()
        val = rest.strip()
        if not val:
            current_list_key = key
            list_acc = []
            continue
        if val.startswith("[") and val.endswith("]"):
            items = [_strip_quotes(x) for x in val[1:-1].split(",") if x.strip()]
            meta[key] = ", ".join(items)
        else:
            meta[key] = _strip_quotes(val)
    flush_list()
    return meta, body, body_start_line


def normalize_link_target(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("[[") and cleaned.endswith("]]"):
        cleaned = cleaned[2:-2]
    cleaned = cleaned.split("|", 1)[0].split("#", 1)[0].strip()
    return cleaned


def parse_markdown(rel_path: str, text: str) -> ParsedDoc:
    fm, body, body_start_line = parse_frontmatter(text)
    stem = rel_path.rsplit("/", 1)[-1]
    if stem.lower().endswith(".md"):
        stem = stem[:-3]

    heading_match = HEADING_RE.search(body)
    title = fm.get("title") or fm.get("topic") or (heading_match.group(1).strip() if heading_match else stem.replace("-", " ").replace("_", " ").title())
    description = fm.get("description") or fm.get("summary") or ""
    if not description:
        for line in body.splitlines():
            s = line.strip()
            if s and not s.startswith("#") and not s.startswith(">") and not s.startswith("```"):
                description = s[:220]
                break

    raw_tags = fm.get("tags", "")
    tags = tuple(t.strip().lower() for t in raw_tags.split(",") if t.strip())

    seen_links: list[str] = []
    seen_set: set[str] = set()
    for m in WIKILINK_RE.finditer(text):
        target = normalize_link_target(m.group(1))
        if target and target not in seen_set:
            seen_set.add(target)
            seen_links.append(target)

    superseded_by = normalize_link_target(fm.get("superseded_by", ""))
    version = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:16]

    return ParsedDoc(
        rel_path=rel_path.replace("\\", "/"),
        scope=infer_scope(rel_path),
        name=stem,
        title=title,
        description=description,
        body=body,
        body_start_line=body_start_line,
        doc_type=fm.get("type", ""),
        status=fm.get("status", ""),
        updated=fm.get("updated", ""),
        as_of=fm.get("as_of", ""),
        valid_from=fm.get("valid_from", fm.get("updated", "")),
        superseded_by=superseded_by,
        provenance=fm.get("provenance", fm.get("source", "")),
        tags=tags,
        links=tuple(seen_links),
        version=version,
        frontmatter=fm,
    )


def chunk_document(doc: ParsedDoc, max_chars: int = 1200) -> list[str]:
    header = f"{doc.title}\n{doc.description}\n{' '.join(doc.tags)}".strip()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", doc.body) if p.strip()]
    if not paragraphs:
        return [header or doc.name]
    chunks: list[str] = []
    current = header
    for para in paragraphs:
        if len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n\n{para}" if current else para
        else:
            if current:
                chunks.append(current)
            current = para[:max_chars]
    if current:
        chunks.append(current)
    return chunks[:8]
