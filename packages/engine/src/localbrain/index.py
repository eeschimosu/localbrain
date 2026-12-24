"""SQLite FTS5 + vector hybrid index, wikilink graph, supersession ranking, and lint."""

from __future__ import annotations

import array
import os
import re
import sqlite3
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import BrainConfig
from .embeddings import Embedder, dot_similarity, get_embedder, pack_vector, unpack_vector
from .parser import ParsedDoc, chunk_document, parse_markdown

SCHEMA_VERSION = "2"
# BM25 column weights: path (unindexed), name, title, description, tags, body
BM25_WEIGHTS = (0.0, 8.0, 6.0, 5.0, 4.0, 1.0)
TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
PHRASE_RE = re.compile(r'"([^"]+)"')
STOPWORDS = frozenset(
    """a an the and or but if then than so to of in on at by for from with without into onto over under
    about above after before again all also am any are as be been being both can could did do does doing done down
    each few further had has have having he her here hers him his how i im ive id me my myself no nor not now off
    once only other our ours out own same she should some such that thats their theirs them there these they this
    those through too until up very was we were what whats when where which while who whom why will would you your
    yours yes yeah ok okay sure please thanks thank let lets just like get got make made need needs want see look
    check run add fix new old more less much many still really maybe think thing things know way it its is going go
    one two us dont didnt doesnt isnt arent wasnt cant wont should shouldnt right well even ever every via per today
    currently time something anything everything using""".split()
)


@dataclass
class SearchHit:
    path: str
    line: int | None
    scope: str
    title: str
    description: str
    updated: str
    score: float
    arms: list[str]
    status: str
    proposed: bool
    as_of: str
    valid_from: str
    superseded_by: str | None
    provenance: str
    tags: list[str]
    snippet: str

    def to_dict(self) -> dict:
        return asdict(self)


def connect_db(path: Path | str, timeout: float = 5.0) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=timeout, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA cache_size=-16000")
    except sqlite3.OperationalError:
        pass
    return con


def _strip_rel_prefix(raw: str) -> str:
    norm = raw.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _normalize_segment(seg: str) -> str:
    return unicodedata.normalize("NFC", seg.strip().strip("/")).casefold()


def _is_excluded(path: str, exclude_prefixes: tuple[str, ...] | None) -> bool:
    if not exclude_prefixes:
        return False
    norm = _strip_rel_prefix(path)
    first = _normalize_segment(norm.split("/", 1)[0])
    excluded = {_normalize_segment(p) for p in exclude_prefixes if p}
    return first in excluded


def ensure_schema(con: sqlite3.Connection) -> None:
    try:
        row = con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        current = row["value"] if row else None
    except sqlite3.OperationalError:
        current = None

    if current == SCHEMA_VERSION:
        # Ensure new performance index exists on existing v2 databases without migration reset
        try:
            idx_row = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_vecs_backend'"
            ).fetchone()
            if not idx_row:
                con.execute("CREATE INDEX IF NOT EXISTS idx_vecs_backend ON vecs(backend)")
        except sqlite3.OperationalError:
            pass
        return

    con.execute("BEGIN IMMEDIATE")
    try:
        try:
            row = con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            current = row["value"] if row else None
        except sqlite3.OperationalError:
            current = None

        if current == SCHEMA_VERSION:
            con.execute("COMMIT")
            return

        if current is not None:
            con.execute("DROP TABLE IF EXISTS docs")
            con.execute("DROP TABLE IF EXISTS fts")
            con.execute("DROP TABLE IF EXISTS links")
            con.execute("DROP TABLE IF EXISTS vecs")

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS docs(
                id INTEGER PRIMARY KEY,
                path TEXT UNIQUE NOT NULL,
                scope TEXT NOT NULL,
                name TEXT NOT NULL,
                mtime_ns INTEGER NOT NULL,
                size INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                updated TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                version TEXT NOT NULL,
                status TEXT NOT NULL,
                as_of TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                superseded_by TEXT NOT NULL,
                successor TEXT,
                provenance TEXT NOT NULL,
                tags TEXT NOT NULL,
                body_start_line INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS vecs(
                path TEXT NOT NULL,
                chunk INTEGER NOT NULL,
                version TEXT NOT NULL,
                backend TEXT NOT NULL,
                v BLOB NOT NULL,
                PRIMARY KEY(path, chunk)
            )
            """
        )
        con.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
                path UNINDEXED,
                name,
                title,
                description,
                tags,
                body,
                tokenize='porter unicode61'
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS links(
                src TEXT NOT NULL,
                target TEXT NOT NULL,
                dst TEXT
            )
            """
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_links_src ON links(src)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_links_dst ON links(dst)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_docs_scope ON docs(scope)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_vecs_backend ON vecs(backend)")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS meta(
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        con.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
            (SCHEMA_VERSION,),
        )
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def _walk_markdown(cfg: BrainConfig) -> list[tuple[str, Path, os.stat_result]]:
    results: list[tuple[str, Path, os.stat_result]] = []
    root = cfg.root
    if not root.is_dir():
        return results
    root_real = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir
        # Prune skipped and symlinked directories in place
        pruned: list[str] = []
        for d in sorted(dirnames):
            dir_full = Path(dirpath) / d
            if dir_full.is_symlink():
                continue
            cand = f"{rel_dir}/{d}" if rel_dir else d
            if d.startswith(".") or cfg.should_skip(cand + "/x"):
                continue
            pruned.append(d)
        dirnames[:] = pruned

        for fname in sorted(filenames):
            if not fname.lower().endswith(".md"):
                continue
            if fname in ("README.md", "MEMORY.md", "CLAUDE.md", "AGENTS.md") and not rel_dir:
                continue
            rel = f"{rel_dir}/{fname}" if rel_dir else fname
            if cfg.should_skip(rel):
                continue
            full = Path(dirpath) / fname
            if full.is_symlink():
                continue
            try:
                full.resolve().relative_to(root_real)
                st = full.stat()
            except (OSError, ValueError):
                continue
            results.append((rel, full, st))
    return results


def _resolve_target(target: str, path_map: dict[str, str], stem_map: dict[str, list[str]]) -> str | None:
    if not target:
        return None
    norm = _strip_rel_prefix(target)
    if norm in path_map:
        return path_map[norm]
    if f"{norm}.md" in path_map:
        return path_map[f"{norm}.md"]
    key = norm.rsplit("/", 1)[-1].lower()
    if key.endswith(".md"):
        key = key[:-3]
    cands = stem_map.get(key)
    if cands and len(cands) == 1:
        return cands[0]
    if cands:
        for c in cands:
            if c.lower().endswith(norm.lower()) or c.lower().endswith(f"{norm.lower()}.md"):
                return c
        return cands[0]
    return None


def _resolve_all_links_and_successors(con: sqlite3.Connection) -> None:
    rows = con.execute("SELECT path, name, superseded_by FROM docs").fetchall()
    path_map: dict[str, str] = {}
    stem_map: dict[str, list[str]] = {}
    for row in rows:
        p = row["path"]
        path_map[p] = p
        path_map[p.lower()] = p
        stem = row["name"].lower()
        stem_map.setdefault(stem, []).append(p)

    doc_updates: list[tuple[str | None, str]] = []
    for row in rows:
        sup = row["superseded_by"]
        succ = _resolve_target(sup, path_map, stem_map) if sup else None
        doc_updates.append((succ, row["path"]))
    if doc_updates:
        con.executemany("UPDATE docs SET successor=? WHERE path=?", doc_updates)

    link_rows = con.execute("SELECT rowid, target FROM links").fetchall()
    link_updates = [(_resolve_target(lrow["target"], path_map, stem_map), lrow["rowid"]) for lrow in link_rows]
    if link_updates:
        con.executemany("UPDATE links SET dst=? WHERE rowid=?", link_updates)


def build_or_update_index(
    cfg: BrainConfig,
    *,
    rebuild: bool = False,
    embed: bool = True,
    embedder: Embedder | None = None,
) -> dict:
    """Build or incrementally update the index without holding a SQLite write lock during parsing/embedding."""
    t0 = time.perf_counter()
    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)

        # 1. Snapshot existing metadata using a non-blocking read (no write lock held yet)
        if rebuild:
            snapshot_existing: dict[str, tuple[int, int, str]] = {}
            snapshot_vecs: dict[str, tuple[str, str]] = {}
        else:
            snapshot_existing = {
                row["path"]: (row["mtime_ns"], row["size"], row["version"])
                for row in con.execute("SELECT path, mtime_ns, size, version FROM docs").fetchall()
            }
            snapshot_vecs = {
                row["path"]: (row["version"], row["backend"])
                for row in con.execute("SELECT DISTINCT path, version, backend FROM vecs").fetchall()
            }

        # 2. Walk, parse, and compute embeddings OUTSIDE any SQLite write transaction
        files = _walk_markdown(cfg)
        seen_paths: set[str] = set()
        parsed_changed: list[tuple[ParsedDoc, os.stat_result]] = []
        stat_only_updates: list[tuple[int, int, str]] = []
        all_docs_for_embed: dict[str, ParsedDoc] = {}

        for rel, full, st in files:
            seen_paths.add(rel)
            try:
                text = full.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            doc = parse_markdown(rel, text)
            prev = snapshot_existing.get(rel)
            if prev and prev[2] == doc.version:
                if prev[0] != st.st_mtime_ns or prev[1] != st.st_size:
                    stat_only_updates.append((st.st_mtime_ns, st.st_size, rel))
                all_docs_for_embed[rel] = doc
                continue
            parsed_changed.append((doc, st))
            all_docs_for_embed[rel] = doc

        backend_name = "none"
        prepared_vecs: dict[str, tuple[str, list[bytes]]] = {}
        embedded_chunks = 0
        if embed:
            emb = embedder or get_embedder(cfg.embed_backend, cfg.onnx_model_dir, cfg.socket_path)
            if emb is not None:
                backend_name = emb.name
                changed_set = {doc.rel_path for doc, _st in parsed_changed}
                to_embed: list[ParsedDoc] = [doc for doc, _st in parsed_changed]
                for rel, doc in all_docs_for_embed.items():
                    if rel in changed_set:
                        continue
                    vinfo = snapshot_vecs.get(rel)
                    if vinfo is None or vinfo[0] != doc.version or vinfo[1] != emb.name:
                        to_embed.append(doc)

                if to_embed:
                    all_chunks: list[str] = []
                    chunk_slices: list[tuple[ParsedDoc, int, int]] = []
                    for doc in to_embed:
                        chunks = chunk_document(doc)
                        start = len(all_chunks)
                        all_chunks.extend(chunks)
                        chunk_slices.append((doc, start, len(all_chunks)))
                    all_vectors = emb.embed(all_chunks) if all_chunks else []
                    for doc, start, end in chunk_slices:
                        packed = [pack_vector(vec) for vec in all_vectors[start:end]]
                        prepared_vecs[doc.rel_path] = (doc.version, packed)
                        embedded_chunks += len(packed)

        # 3. Apply all mutations atomically inside BEGIN IMMEDIATE (short write lock, readers never see empty DB)
        con.execute("BEGIN IMMEDIATE")
        try:
            if rebuild:
                con.execute("DELETE FROM docs")
                con.execute("DELETE FROM fts")
                con.execute("DELETE FROM links")
                con.execute("DELETE FROM vecs")
                current_existing: dict[str, tuple[int, int, str]] = {}
            else:
                current_existing = {
                    row["path"]: (row["mtime_ns"], row["size"], row["version"])
                    for row in con.execute("SELECT path, mtime_ns, size, version FROM docs").fetchall()
                }

            added = 0
            updated = 0
            unchanged = len(seen_paths) - len(parsed_changed)

            if stat_only_updates and not rebuild:
                con.executemany("UPDATE docs SET mtime_ns=?, size=? WHERE path=?", stat_only_updates)

            for doc, st in parsed_changed:
                if doc.rel_path not in current_existing:
                    added += 1
                else:
                    updated += 1
                con.execute(
                    """
                    INSERT INTO docs(path, scope, name, mtime_ns, size, title, description, updated, doc_type,
                        version, status, as_of, valid_from, superseded_by, successor, provenance, tags, body_start_line)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        scope=excluded.scope, name=excluded.name, mtime_ns=excluded.mtime_ns, size=excluded.size,
                        title=excluded.title, description=excluded.description, updated=excluded.updated,
                        doc_type=excluded.doc_type, version=excluded.version, status=excluded.status,
                        as_of=excluded.as_of, valid_from=excluded.valid_from, superseded_by=excluded.superseded_by,
                        provenance=excluded.provenance, tags=excluded.tags, body_start_line=excluded.body_start_line
                    """,
                    (
                        doc.rel_path,
                        doc.scope,
                        doc.name,
                        st.st_mtime_ns,
                        st.st_size,
                        doc.title,
                        doc.description,
                        doc.updated,
                        doc.doc_type,
                        doc.version,
                        doc.status,
                        doc.as_of,
                        doc.valid_from,
                        doc.superseded_by,
                        doc.provenance,
                        ",".join(doc.tags),
                        doc.body_start_line,
                    ),
                )
                con.execute("DELETE FROM fts WHERE path=?", (doc.rel_path,))
                con.execute(
                    "INSERT INTO fts(path, name, title, description, tags, body) VALUES(?, ?, ?, ?, ?, ?)",
                    (doc.rel_path, doc.name, doc.title, doc.description, " ".join(doc.tags), doc.body),
                )
                con.execute("DELETE FROM links WHERE src=?", (doc.rel_path,))
                if doc.links:
                    con.executemany(
                        "INSERT INTO links(src, target, dst) VALUES(?, ?, NULL)",
                        [(doc.rel_path, target) for target in doc.links],
                    )

            deleted = 0
            for old_path in set(current_existing.keys()) - seen_paths:
                deleted += 1
                con.execute("DELETE FROM docs WHERE path=?", (old_path,))
                con.execute("DELETE FROM fts WHERE path=?", (old_path,))
                con.execute("DELETE FROM links WHERE src=?", (old_path,))
                con.execute("DELETE FROM vecs WHERE path=?", (old_path,))

            if added or updated or deleted or rebuild:
                _resolve_all_links_and_successors(con)

            for rel_path, (doc_version, packed_vecs) in prepared_vecs.items():
                con.execute("DELETE FROM vecs WHERE path=?", (rel_path,))
                if packed_vecs:
                    con.executemany(
                        "INSERT INTO vecs(path, chunk, version, backend, v) VALUES(?, ?, ?, ?, ?)",
                        [(rel_path, idx, doc_version, backend_name, blob) for idx, blob in enumerate(packed_vecs)],
                    )

            now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('last_update', ?)", (now_iso,))
            con.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('embed_backend', ?)", (backend_name,))
            con.execute("COMMIT")
        except Exception:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        total_docs = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        return {
            "total_docs": total_docs,
            "added": added,
            "updated": updated,
            "deleted": deleted,
            "unchanged": unchanged,
            "embedded_chunks": embedded_chunks,
            "embed_backend": backend_name,
            "elapsed_ms": elapsed_ms,
            "index_path": str(cfg.index_path),
        }
    finally:
        con.close()


def _build_fts_query(raw_query: str) -> tuple[str, list[str]]:
    phrases = PHRASE_RE.findall(raw_query)
    without_phrases = PHRASE_RE.sub(" ", raw_query)
    raw_tokens = [t.lower() for t in TOKEN_RE.findall(without_phrases)]
    terms = [t for t in raw_tokens if t not in STOPWORDS and len(t) > 1]
    if not terms and raw_tokens:
        terms = raw_tokens

    clauses: list[str] = []
    for p in phrases:
        clean_p = p.replace('"', "").strip()
        if clean_p:
            clauses.append(f'"{clean_p}"')
    for t in terms:
        clauses.append(f'"{t}"*')

    if not clauses:
        return "", []
    # Use OR for broad recall when >2 terms so BM25 naturally ranks docs matching more terms higher
    op = " AND " if len(clauses) <= 2 else " OR "
    return op.join(clauses), terms + [p.lower() for p in phrases]


def _find_best_line(root: Path, rel_path: str, body_start_line: int, terms: list[str]) -> tuple[int | None, str]:
    full = root / rel_path
    if full.is_symlink() or not full.is_file():
        return None, ""
    try:
        full.resolve().relative_to(root.resolve())
        lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
    except (OSError, ValueError):
        return None, ""

    best_score = 0
    best_idx = -1
    for i in range(max(0, body_start_line - 1), len(lines)):
        low = lines[i].lower()
        if not low.strip():
            continue
        score = sum(1 for t in terms if t in low)
        if score > best_score:
            best_score = score
            best_idx = i

    if best_idx >= 0:
        return best_idx + 1, lines[best_idx].strip()[:200]
    for i in range(max(0, body_start_line - 1), len(lines)):
        if lines[i].strip() and not lines[i].strip().startswith("#"):
            return i + 1, lines[i].strip()[:200]
    return body_start_line, ""


def _valid_on(doc_valid_from: str, as_of: str | None) -> bool:
    if not as_of or not doc_valid_from:
        return True
    return doc_valid_from[:10] <= as_of[:10]


def _resolve_live_successor(
    start_path: str,
    docs_by_path: dict[str, sqlite3.Row],
    as_of: str | None,
) -> str | None:
    """Follow multi-hop supersession chains (A -> B -> C) with cycle guard."""
    visited: set[str] = {start_path}
    cur = start_path
    latest: str | None = None
    while True:
        row = docs_by_path.get(cur)
        if not row:
            break
        succ = row["successor"]
        if not succ or succ in visited or succ not in docs_by_path:
            break
        if not _valid_on(docs_by_path[succ]["valid_from"], as_of):
            break
        visited.add(succ)
        latest = succ
        cur = succ
    return latest


def _index_is_stale(
    cfg: BrainConfig,
    con: sqlite3.Connection,
    *,
    need_backend: str | None = None,
) -> bool:
    recorded = {
        row["path"]: (row["mtime_ns"], row["size"])
        for row in con.execute("SELECT path, mtime_ns, size FROM docs").fetchall()
    }
    files = _walk_markdown(cfg)
    if len(files) != len(recorded):
        return True
    for rel, _full, st in files:
        prev = recorded.get(rel)
        if prev is None or prev[0] != st.st_mtime_ns or prev[1] != st.st_size:
            return True
    if need_backend and recorded:
        vec_count = con.execute(
            "SELECT COUNT(DISTINCT path) FROM vecs WHERE backend=?",
            (need_backend,),
        ).fetchone()[0]
        if vec_count < len(recorded):
            return True
    return False


def search_brain(
    cfg: BrainConfig,
    query: str,
    *,
    k: int = 8,
    scopes: list[str] | None = None,
    as_of: str | None = None,
    use_vectors: bool = True,
    embedder: Embedder | None = None,
    auto_update: bool = True,
    exclude_prefixes: tuple[str, ...] | None = None,
    include_proposed: bool = False,
) -> tuple[list[SearchHit], float]:
    t0 = time.perf_counter()
    emb: Embedder | None = None
    if use_vectors:
        emb = embedder or get_embedder(cfg.embed_backend, cfg.onnx_model_dir, cfg.socket_path)

    if auto_update and not cfg.index_path.is_file():
        build_or_update_index(cfg, rebuild=False, embed=use_vectors, embedder=emb)

    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)
        if auto_update:
            need_backend = emb.name if (use_vectors and emb is not None) else None
            if _index_is_stale(cfg, con, need_backend=need_backend):
                try:
                    build_or_update_index(cfg, rebuild=False, embed=use_vectors, embedder=emb)
                except sqlite3.OperationalError:
                    # Another writer holds the index lock; serve from the existing committed snapshot
                    pass

        fts_query, terms = _build_fts_query(query)
        if not fts_query and not query.strip():
            return [], 0.0

        scope_set = {s.strip().lower() for s in scopes if s.strip()} if scopes else None
        if scope_set and "all" in scope_set:
            scope_set = None

        docs_by_path: dict[str, sqlite3.Row] = {
            row["path"]: row for row in con.execute("SELECT * FROM docs").fetchall()
        }

        def _eligible(row: sqlite3.Row) -> bool:
            if _is_excluded(row["path"], exclude_prefixes):
                return False
            if not include_proposed and row["status"].lower() == "proposed":
                return False
            if scope_set and row["scope"] not in scope_set:
                return False
            return _valid_on(row["valid_from"], as_of)

        bm25_ranks: dict[str, int] = {}
        if fts_query:
            sql = """
                SELECT path, bm25(fts, ?, ?, ?, ?, ?, ?) AS rank
                FROM fts
                WHERE fts MATCH ?
                ORDER BY rank ASC
                LIMIT 60
            """
            try:
                rows = con.execute(sql, (*BM25_WEIGHTS, fts_query)).fetchall()
            except sqlite3.OperationalError:
                rows = []
            rank_pos = 1
            for r in rows:
                d = docs_by_path.get(r["path"])
                if not d or not _eligible(d):
                    continue
                bm25_ranks[r["path"]] = rank_pos
                rank_pos += 1

        vec_ranks: dict[str, int] = {}
        if use_vectors and emb is not None:
            q_vec = array.array("f", emb.embed([query])[0])
            best_sim: dict[str, float] = {}
            for vrow in con.execute("SELECT path, v FROM vecs WHERE backend=?", (emb.name,)):
                p = vrow["path"]
                d = docs_by_path.get(p)
                if not d or not _eligible(d):
                    continue
                sim = dot_similarity(q_vec, unpack_vector(vrow["v"]))
                if sim > best_sim.get(p, -1.0):
                    best_sim[p] = sim
            min_sim = 0.25 if emb.name.startswith("onnx") else 0.18
            ranked_vec = sorted(
                ((p, s) for p, s in best_sim.items() if s >= min_sim),
                key=lambda item: item[1],
                reverse=True,
            )[:60]
            for idx, (p, _sim) in enumerate(ranked_vec, start=1):
                vec_ranks[p] = idx

        # Reciprocal Rank Fusion
        rrf_k = 40.0
        scores: dict[str, float] = {}
        arms_map: dict[str, list[str]] = {}
        all_candidates = set(bm25_ranks.keys()) | set(vec_ranks.keys())

        for p in all_candidates:
            score = 0.0
            arms: list[str] = []
            if p in bm25_ranks:
                score += 1.35 / (rrf_k + bm25_ranks[p])
                arms.append("bm25")
            if p in vec_ranks:
                score += 1.00 / (rrf_k + vec_ranks[p])
                arms.append("vec")
            d = docs_by_path[p]
            # Exact title / filename boost
            q_low = query.lower().strip()
            if q_low and (q_low in d["title"].lower() or q_low in d["name"].lower()):
                score += 0.015
            scores[p] = score
            arms_map[p] = arms

        # Multi-hop supersession awareness (A -> B -> C with cycle guard)
        for p in list(scores.keys()):
            succ_path = _resolve_live_successor(p, docs_by_path, as_of)
            if succ_path and _eligible(docs_by_path[succ_path]):
                old_score = scores[p]
                if succ_path not in scores or scores[succ_path] <= old_score:
                    scores[succ_path] = old_score + 0.002
                    arms_map.setdefault(succ_path, [])
                    if "successor" not in arms_map[succ_path]:
                        arms_map[succ_path].append("successor")
                scores[p] = old_score * 0.85

        ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)[: max(1, min(k, 50))]
        hits: list[SearchHit] = []
        for p, score in ordered:
            d = docs_by_path[p]
            effective_superseded = _resolve_live_successor(p, docs_by_path, as_of)
            if effective_superseded and _is_excluded(effective_superseded, exclude_prefixes):
                effective_superseded = None
            line_no, snippet = _find_best_line(cfg.root, p, int(d["body_start_line"]), terms)
            hits.append(
                SearchHit(
                    path=p,
                    line=line_no,
                    scope=d["scope"],
                    title=d["title"],
                    description=d["description"],
                    updated=d["updated"],
                    score=round(score, 5),
                    arms=arms_map.get(p, []),
                    status=d["status"],
                    proposed=(d["status"].lower() == "proposed"),
                    as_of=d["as_of"],
                    valid_from=d["valid_from"],
                    superseded_by=effective_superseded,
                    provenance=d["provenance"],
                    tags=[t for t in d["tags"].split(",") if t],
                    snippet=snippet or d["description"],
                )
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return hits, elapsed_ms
    finally:
        con.close()


def get_links(
    cfg: BrainConfig,
    page: str,
    direction: str = "both",
    *,
    exclude_prefixes: tuple[str, ...] | None = None,
) -> dict:
    if not cfg.index_path.is_file():
        build_or_update_index(cfg)
    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)
        rows = con.execute("SELECT path, name FROM docs").fetchall()
        target_path: str | None = None
        norm = _strip_rel_prefix(page)
        for r in rows:
            if _is_excluded(r["path"], exclude_prefixes):
                continue
            if r["path"] == norm or r["path"] == f"{norm}.md" or r["name"].lower() == norm.lower():
                target_path = r["path"]
                break
        if not target_path:
            return {"page": page, "resolved": None, "incoming": [], "outgoing": []}

        outgoing: list[dict] = []
        incoming: list[dict] = []
        if direction in ("both", "out"):
            for r in con.execute("SELECT target, dst FROM links WHERE src=?", (target_path,)).fetchall():
                dst = r["dst"]
                if dst and _is_excluded(dst, exclude_prefixes):
                    continue
                outgoing.append({"target": r["target"], "resolved": dst})
        if direction in ("both", "in"):
            for r in con.execute("SELECT src, target FROM links WHERE dst=?", (target_path,)).fetchall():
                if _is_excluded(r["src"], exclude_prefixes):
                    continue
                incoming.append({"source": r["src"], "target": r["target"]})
        return {"page": page, "resolved": target_path, "incoming": incoming, "outgoing": outgoing}
    finally:
        con.close()


def get_graph(cfg: BrainConfig, *, exclude_prefixes: tuple[str, ...] | None = None) -> dict:
    if not cfg.index_path.is_file():
        build_or_update_index(cfg)
    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)
        nodes: list[dict] = []
        included_ids: set[str] = set()
        for r in con.execute(
            "SELECT path, title, scope, status, updated, successor, tags FROM docs ORDER BY path"
        ).fetchall():
            if _is_excluded(r["path"], exclude_prefixes):
                continue
            included_ids.add(r["path"])
            succ = r["successor"]
            if succ and _is_excluded(succ, exclude_prefixes):
                succ = None
            nodes.append(
                {
                    "id": r["path"],
                    "title": r["title"],
                    "scope": r["scope"],
                    "status": r["status"],
                    "updated": r["updated"],
                    "superseded_by": succ,
                    "tags": [t for t in r["tags"].split(",") if t],
                }
            )
        edges: list[dict] = []
        seen_edges: set[tuple[str, str, str]] = set()
        for r in con.execute("SELECT src, dst FROM links WHERE dst IS NOT NULL").fetchall():
            if r["src"] not in included_ids or r["dst"] not in included_ids:
                continue
            key = (r["src"], r["dst"], "wikilink")
            if key not in seen_edges and r["src"] != r["dst"]:
                seen_edges.add(key)
                edges.append({"source": r["src"], "target": r["dst"], "kind": "wikilink"})
        for r in con.execute("SELECT path, successor FROM docs WHERE successor IS NOT NULL").fetchall():
            if r["path"] not in included_ids or r["successor"] not in included_ids:
                continue
            key = (r["path"], r["successor"], "supersedes")
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"source": r["path"], "target": r["successor"], "kind": "supersedes"})
        return {"nodes": nodes, "edges": edges}
    finally:
        con.close()


def lint_brain(cfg: BrainConfig) -> dict:
    if not cfg.index_path.is_file():
        build_or_update_index(cfg)
    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)
        missing_status: list[str] = []
        missing_updated: list[str] = []
        dangling_supersession: list[dict] = []
        by_title: dict[str, list[str]] = {}

        for r in con.execute("SELECT path, scope, title, status, updated, superseded_by, successor FROM docs").fetchall():
            if r["scope"] == "wiki" and not r["status"]:
                missing_status.append(r["path"])
            if not r["updated"]:
                missing_updated.append(r["path"])
            if r["superseded_by"] and not r["successor"]:
                dangling_supersession.append({"path": r["path"], "superseded_by": r["superseded_by"]})
            key = r["title"].strip().lower()
            by_title.setdefault(key, []).append(r["path"])

        unresolved = [
            {"source": r["src"], "target": r["target"]}
            for r in con.execute("SELECT src, target FROM links WHERE dst IS NULL ORDER BY src, target").fetchall()
        ]
        duplicates = [{"title": k, "paths": v} for k, v in by_title.items() if len(v) > 1]
        return {
            "missing_status": missing_status,
            "missing_updated": missing_updated,
            "dangling_supersession": dangling_supersession,
            "unresolved_links": unresolved,
            "duplicate_topics": duplicates,
        }
    finally:
        con.close()


def index_stats(cfg: BrainConfig) -> dict:
    if not cfg.index_path.is_file():
        build_or_update_index(cfg)
    con = connect_db(cfg.index_path)
    try:
        ensure_schema(con)
        total_docs = con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        total_links = con.execute("SELECT COUNT(*) FROM links").fetchone()[0]
        resolved_links = con.execute("SELECT COUNT(*) FROM links WHERE dst IS NOT NULL").fetchone()[0]
        vec_docs = con.execute("SELECT COUNT(DISTINCT path) FROM vecs").fetchone()[0]
        vec_chunks = con.execute("SELECT COUNT(*) FROM vecs").fetchone()[0]
        superseded_docs = con.execute("SELECT COUNT(*) FROM docs WHERE successor IS NOT NULL").fetchone()[0]
        scopes = {
            r["scope"]: r["c"]
            for r in con.execute("SELECT scope, COUNT(*) AS c FROM docs GROUP BY scope ORDER BY scope").fetchall()
        }
        meta = {r["key"]: r["value"] for r in con.execute("SELECT key, value FROM meta").fetchall()}
        db_bytes = cfg.index_path.stat().st_size if cfg.index_path.is_file() else 0
        wal_path = Path(str(cfg.index_path) + "-wal")
        wal_bytes = wal_path.stat().st_size if wal_path.is_file() else 0
        return {
            "total_docs": total_docs,
            "scopes": scopes,
            "vector_docs": vec_docs,
            "vector_chunks": vec_chunks,
            "vector_coverage": round((vec_docs / total_docs), 3) if total_docs else 1.0,
            "links_total": total_links,
            "links_resolved": resolved_links,
            "links_resolution_rate": round((resolved_links / total_links), 3) if total_links else 1.0,
            "superseded_docs": superseded_docs,
            "embed_backend": meta.get("embed_backend", "none"),
            "last_update": meta.get("last_update", ""),
            "db_bytes": db_bytes,
            "wal_bytes": wal_bytes,
            "index_path": str(cfg.index_path),
        }
    finally:
        con.close()
