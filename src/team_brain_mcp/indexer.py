"""SQLite FTS5 chunked search, code example index, and Recursive CTE GraphRAG indexer."""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import unicodedata
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from team_brain_mcp.sync import DATA_SUBDIRS

FRONTMATTER_RE = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)
WIKILINK_RE = re.compile(r"\[\[([^\]|]+?)(?:\|[^\]]+?)?\]\]")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
COLUMNS_RE = re.compile(r"^- Cột:\s*(.+?)\s*$", re.MULTILINE)
FENCE_START_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ỹ_]+", re.UNICODE)

VI_STOPWORDS: frozenset[str] = frozenset(
    {
        "la", "cua", "va", "hoac", "nhung", "thi", "ma", "de", "cho", "voi",
        "ve", "tu", "den", "trong", "ngoai", "tren", "duoi", "khi", "luc",
        "giua", "tai", "sao", "lam", "cach", "nao", "gi", "cac", "mot", "duoc",
        "bi", "phai", "can", "nen", "se", "da", "dang", "khac", "nhau", "theo",
        "qua", "vao", "buoc", "nhieu", "it", "ra", "hay", "nhu", "the",
        "how", "what", "why", "when", "where", "which", "is", "are", "the",
        "in", "on", "of", "to", "for", "with", "and", "or",
    }
)

# Multi-word normalized Vietnamese phrases mapped to technical synonyms.
PHRASE_SYNONYMS: dict[str, list[str]] = {
    "chi doc": ["readonly", "read"],
    "quyen ghi": ["readonly"],
    "tu test": ["selftest", "simulator", "cte"],
    "tang dong": ["row", "tablelayout"],
    "chay cham": ["performance", "pg_stat_statements", "pruning"],
    "thu tuc": ["procedure", "usp"],
    "bo dau": ["unaccent"],
    "anh huong": ["depend", "dependencies"],
}

# Single-token normalized synonyms kept within the same OR group.
TOKEN_SYNONYMS: dict[str, list[str]] = {
    "postgres": ["postgresql"],
    "postgresql": ["postgres"],
    "ham": ["function", "ufn"],
    "function": ["ham"],
    "bang": ["table"],
    "table": ["bang"],
    "the": ["tag"],
    "nhom": ["isgroup"],
}


BUSY_TIMEOUT_MS = 15_000
WAL_SIZE_LIMIT_BYTES = 4 * 1024 * 1024
SKILL_PHRASE_BONUS = 8.0


def normalize_vi(text: str) -> str:
    """Fold Vietnamese diacritics into ASCII lowercase for accent-insensitive search."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower()


def _slugify(text: str) -> str:
    """Convert a Markdown heading into a stable URL-style ASCII slug."""
    ascii_text = normalize_vi(text)
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or "section"


def _strip_wikilinks(text: str) -> str:
    """Replace [[target|alias]] or [[target]] with readable text."""
    return re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]+?))?\]\]", lambda m: m.group(2) or m.group(1), text)


def _ensure_list(val: Any) -> list[str]:
    """Coerce YAML scalar or list values into a clean list of strings."""
    if val is None:
        return []
    if isinstance(val, list):
        return [str(item).strip() for item in val if str(item).strip()]
    if isinstance(val, str):
        return [part.strip() for part in val.split(",") if part.strip()]
    return [str(val).strip()]


def _parse_search_weight(val: Any) -> float:
    """Frontmatter search_weight in (0, 1]: below 1 ranks a lookup listing after explanatory docs."""
    try:
        weight = float(val)
    except (TypeError, ValueError):
        return 1.0
    return weight if 0.0 < weight <= 1.0 else 1.0


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, Any], str]:
    """Split optional YAML frontmatter from Markdown body text, stripping UTF-8 BOM if present."""
    cleaned = raw_text.lstrip("\ufeff")
    match = FRONTMATTER_RE.match(cleaned)
    if not match:
        return {}, cleaned
    try:
        parsed = yaml.safe_load(match.group(1)) or {}
        if not isinstance(parsed, dict):
            parsed = {}
    except yaml.YAMLError:
        parsed = {}
    body = cleaned[match.end():]
    return parsed, body


@dataclass
class _ChunkRecord:
    chunk_id: str
    doc_id: str
    chunk_index: int
    category: str
    doc_title: str
    heading: str
    tags: str
    content: str


@dataclass
class _CodeSampleRecord:
    sample_id: str
    chunk_id: str
    doc_id: str
    language: str
    heading: str
    code: str


def _split_markdown_chunks(
    doc_id: str,
    category: str,
    doc_title: str,
    tags_str: str,
    body: str,
) -> tuple[list[_ChunkRecord], list[_CodeSampleRecord]]:
    """Split Markdown body by H2/H3 headings while respecting fenced code blocks."""
    lines = body.splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_heading = doc_title
    current_lines: list[str] = []
    in_fence = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            current_lines.append(line)
            continue

        if not in_fence:
            h_match = HEADING_RE.match(line)
            if h_match:
                level = len(h_match.group(1))
                heading_text = _strip_wikilinks(h_match.group(2).strip())
                if level == 1 and not any(l.strip() for l in current_lines):
                    # Fold initial H1 title line into overview section cleanly.
                    current_heading = heading_text
                    current_lines.append(line)
                    continue
                if level in (2, 3):
                    if any(l.strip() for l in current_lines):
                        sections.append((current_heading, current_lines))
                    current_heading = heading_text
                    current_lines = [line]
                    continue

        current_lines.append(line)

    if any(l.strip() for l in current_lines) or not sections:
        sections.append((current_heading, current_lines))

    chunks: list[_ChunkRecord] = []
    code_samples: list[_CodeSampleRecord] = []
    used_slugs: dict[str, int] = {}

    for idx, (heading, sec_lines) in enumerate(sections):
        base_slug = "overview" if idx == 0 and heading == doc_title else _slugify(heading)
        count = used_slugs.get(base_slug, 0) + 1
        used_slugs[base_slug] = count
        slug = base_slug if count == 1 else f"{base_slug}-{count}"
        chunk_id = f"{doc_id}#{slug}"
        sec_text = "\n".join(sec_lines).strip()

        chunks.append(
            _ChunkRecord(
                chunk_id=chunk_id,
                doc_id=doc_id,
                chunk_index=idx,
                category=category,
                doc_title=doc_title,
                heading=heading,
                tags=tags_str,
                content=sec_text,
            )
        )

        # Extract fenced code blocks inside this chunk.
        fence_lang = ""
        fence_buf: list[str] = []
        inside_code = False
        code_idx = 0
        for line in sec_lines:
            s_line = line.strip()
            if not inside_code:
                m_start = FENCE_START_RE.match(s_line)
                if m_start:
                    inside_code = True
                    fence_lang = m_start.group(1).lower() or "text"
                    fence_buf = []
            else:
                if s_line.startswith("```"):
                    code_text = "\n".join(fence_buf).strip()
                    if code_text:
                        code_idx += 1
                        code_samples.append(
                            _CodeSampleRecord(
                                sample_id=f"{chunk_id}:code{code_idx}",
                                chunk_id=chunk_id,
                                doc_id=doc_id,
                                language=fence_lang,
                                heading=heading,
                                code=code_text,
                            )
                        )
                    inside_code = False
                    fence_lang = ""
                    fence_buf = []
                else:
                    fence_buf.append(line)

    return chunks, code_samples


def _is_technical_token(raw_tok: str) -> bool:
    """Detect identifiers like ufn_*, my.context_info, CamelCaseClass, tbl_01, data_only."""
    if "_" in raw_tok:
        return True
    if any(ch.isupper() for ch in raw_tok[1:]) and any(ch.islower() for ch in raw_tok):
        return True
    if re.match(r"^(b[0-9]{2}|vb[0-9]{2}|ufn|usp)", raw_tok.lower()):
        return True
    return False


def _build_query_plan(
    query: str,
    phrase_synonyms: dict[str, list[str]] | None = None,
    token_synonyms: dict[str, list[str]] | None = None,
) -> tuple[str, str, list[tuple[list[str], bool]], list[str]]:
    """Build FTS5 AND/OR queries, concept groups, and bigrams for coverage reranking.

    Returns:
        (and_query, or_query, concept_groups, bigrams) where each concept group is
        (list_of_normalized_alternatives, is_technical_identifier).
    """
    active_phrases = PHRASE_SYNONYMS if phrase_synonyms is None else phrase_synonyms
    active_tokens = TOKEN_SYNONYMS if token_synonyms is None else token_synonyms
    raw_tokens = TOKEN_RE.findall(query)
    if not raw_tokens:
        return "", "", [], []

    norm_query = normalize_vi(query)

    # Filter Vietnamese/English filler stopwords unless every token is a stopword.
    kept_tokens = [tok for tok in raw_tokens if normalize_vi(tok) not in VI_STOPWORDS]
    if not kept_tokens:
        kept_tokens = raw_tokens

    norm_kept = [normalize_vi(tok) for tok in kept_tokens if normalize_vi(tok)]
    bigrams = list(
        dict.fromkeys(f"{norm_kept[i]} {norm_kept[i + 1]}" for i in range(len(norm_kept) - 1))
    )

    word_groups: list[str] = []
    concept_groups: list[tuple[list[str], bool]] = []
    seen_concepts: set[str] = set()

    def _add_group(alts_raw: list[str], is_tech: bool = False) -> None:
        fts_parts: list[str] = []
        norm_alts: list[str] = []
        seen_local: set[str] = set()
        for alt in alts_raw:
            a_low = alt.lower()
            a_norm = normalize_vi(alt)
            for variant in (a_low, a_norm):
                if variant and variant not in seen_local:
                    seen_local.add(variant)
                    escaped = variant.replace('"', '""')
                    # Restrict prefix wildcarding to 4+ chars or technical tokens so short Vietnamese syllables stay exact.
                    fts_parts.append(
                        f'"{escaped}"*' if (len(variant) >= 4 or is_tech) else f'"{escaped}"'
                    )
            if a_norm and a_norm not in norm_alts:
                norm_alts.append(a_norm)

        if fts_parts:
            word_groups.append(f"({' OR '.join(fts_parts)})" if len(fts_parts) > 1 else fts_parts[0])
            concept_groups.append((norm_alts, is_tech))

    # Inject phrase-level synonyms as extra OR-compatible concept groups.
    extra_phrase_terms: list[list[str]] = []
    padded_query = f" {' '.join(TOKEN_RE.findall(norm_query))} "
    for phrase, syns in active_phrases.items():
        # Whole words only: "no cu" must not fire inside "no cua".
        if f" {phrase} " in padded_query:
            extra_phrase_terms.append(syns)

    for raw_tok in kept_tokens:
        r_low = raw_tok.lower()
        n_low = normalize_vi(raw_tok)
        if not n_low or n_low in seen_concepts:
            continue
        seen_concepts.add(n_low)

        alts = [r_low]
        if n_low != r_low:
            alts.append(n_low)
        for syn in active_tokens.get(n_low, []):
            alts.append(syn)
        _add_group(alts, is_tech=_is_technical_token(raw_tok))

    for syns in extra_phrase_terms:
        syn_key = "|".join(syns)
        if syn_key not in seen_concepts:
            seen_concepts.add(syn_key)
            _add_group(syns, is_tech=True)

    if not word_groups:
        return "", "", [], []

    and_query = " AND ".join(word_groups)
    or_query = " OR ".join(word_groups)
    return and_query, or_query, concept_groups, bigrams


def load_custom_synonyms(
    data_dir: Path,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Merge optional <data_dir>/synonyms.yaml (phrases & tokens) onto built-in defaults."""
    phrases: dict[str, list[str]] = {k: list(v) for k, v in PHRASE_SYNONYMS.items()}
    tokens: dict[str, list[str]] = {k: list(v) for k, v in TOKEN_SYNONYMS.items()}

    syn_file = data_dir / "synonyms.yaml"
    if not syn_file.is_file():
        return phrases, tokens

    try:
        parsed = yaml.safe_load(syn_file.read_text(encoding="utf-8-sig", errors="replace")) or {}
    except (OSError, yaml.YAMLError):
        return phrases, tokens

    if not isinstance(parsed, dict):
        return phrases, tokens

    for section, target in (("phrases", phrases), ("tokens", tokens)):
        raw_map = parsed.get(section)
        if not isinstance(raw_map, dict):
            continue
        for raw_key, raw_vals in raw_map.items():
            key = normalize_vi(str(raw_key).strip())
            vals = [normalize_vi(v) for v in _ensure_list(raw_vals) if normalize_vi(v)]
            if not key or not vals:
                continue
            existing = target.get(key, [])
            target[key] = list(dict.fromkeys(existing + vals))

    return phrases, tokens


def _build_fts_queries(
    query: str,
    phrase_synonyms: dict[str, list[str]] | None = None,
    token_synonyms: dict[str, list[str]] | None = None,
) -> tuple[str, str]:
    """Build safe FTS5 MATCH queries (strict AND first, relaxed OR fallback)."""
    and_q, or_q, _, _ = _build_query_plan(
        query, phrase_synonyms=phrase_synonyms, token_synonyms=token_synonyms
    )
    return and_q, or_q


class _Connection(sqlite3.Connection):
    """Plain connection that can be tracked with a weak reference."""


class Indexer:
    """Persistent or in-memory SQLite FTS5 + Code Sample + GraphRAG indexer."""

    SCHEMA_VERSION = "6"

    def __init__(self, db_path: Path | str | None = ":memory:") -> None:
        self.db_path_str = ":memory:" if db_path is None else str(db_path)
        if self.db_path_str != ":memory:":
            resolved = Path(self.db_path_str).expanduser().resolve()
            resolved.parent.mkdir(parents=True, exist_ok=True)
            self.db_path_str = str(resolved)

        self._local = threading.local()
        self._connections: weakref.WeakSet[_Connection] = weakref.WeakSet()
        self._connections_lock = threading.Lock()
        # An in-memory DB lives inside one connection, so every thread has to share it.
        self._shared_conn = self._connect() if self.db_path_str == ":memory:" else None
        if self.db_path_str != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL;")
            self.conn.execute("PRAGMA synchronous = NORMAL;")
            # Without a limit the WAL file keeps its largest size forever.
            self.conn.execute(f"PRAGMA journal_size_limit = {WAL_SIZE_LIMIT_BYTES};")
            self.compact_wal(min_bytes=WAL_SIZE_LIMIT_BYTES)

        self._stem_map: dict[str, str | None] = {}
        self._phrase_synonyms: dict[str, list[str]] = {k: list(v) for k, v in PHRASE_SYNONYMS.items()}
        self._token_synonyms: dict[str, list[str]] = {k: list(v) for k, v in TOKEN_SYNONYMS.items()}
        self._init_schema()
        self._load_stem_map_from_db()
        stored_dir = self.get_state("data_dir")
        if stored_dir:
            self.load_synonyms(Path(stored_dir))

    def _connect(self) -> _Connection:
        conn = sqlite3.connect(
            self.db_path_str, check_same_thread=False, timeout=BUSY_TIMEOUT_MS / 1000, factory=_Connection
        )
        conn.row_factory = sqlite3.Row
        with self._connections_lock:
            self._connections.add(conn)
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        """Connection of the calling thread.

        HTTP requests run in worker threads; sharing one connection made simultaneous
        searches fail with sqlite3.InterfaceError. WAL lets each thread read on its own.
        """
        if self._shared_conn is not None:
            return self._shared_conn
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._local.conn = self._connect()
        return conn

    def load_synonyms(self, data_dir: Path) -> None:
        """Load built-in synonyms merged with optional <data_dir>/synonyms.yaml."""
        self._phrase_synonyms, self._token_synonyms = load_custom_synonyms(data_dir)

    def compact_wal(self, min_bytes: int = 0) -> bool:
        """Merge the WAL into the DB and truncate it; skip quietly when another process is using it."""
        wal_path = Path(f"{self.db_path_str}-wal")
        try:
            if self.db_path_str == ":memory:" or wal_path.stat().st_size <= min_bytes:
                return False
            # Do not let a busy reader stall a tool call for the full connection timeout.
            self.conn.execute("PRAGMA busy_timeout = 1000;")
            try:
                row = self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);").fetchone()
            finally:
                self.conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS};")
            return row is not None and int(row[0]) == 0
        except (OSError, sqlite3.OperationalError):
            return False

    def close(self) -> None:
        """Close the SQLite connections of all threads."""
        with self._connections_lock:
            connections = list(self._connections)
        for conn in connections:
            conn.close()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        # Older persisted DBs lack the v5 columns/tables; drop derived tables so they are recreated.
        meta_cols = {
            str(r[1]) for r in cur.execute("PRAGMA table_info(metadata)").fetchall()
        }
        if meta_cols and not {"when_to_use", "search_weight"} <= meta_cols:
            cur.execute("DROP TABLE IF EXISTS metadata")
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS index_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS metadata (
                doc_id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                tags TEXT NOT NULL,
                raw_content TEXT NOT NULL,
                when_to_use TEXT NOT NULL DEFAULT '',
                search_weight REAL NOT NULL DEFAULT 1.0
            );

            -- Skill selection index: one row per skill, ranked by get_skill / find_skills.
            CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
                doc_id UNINDEXED,
                name,
                title,
                when_to_use,
                keywords,
                summary,
                tokenize = 'unicode61'
            );

            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                category TEXT NOT NULL,
                doc_title TEXT NOT NULL,
                heading TEXT NOT NULL,
                tags TEXT NOT NULL,
                content TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);
            CREATE INDEX IF NOT EXISTS idx_chunks_doc_idx ON chunks(doc_id, chunk_index);

            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                chunk_id UNINDEXED,
                doc_id UNINDEXED,
                category UNINDEXED,
                title,
                heading,
                tags,
                content,
                content_ascii,
                tokenize = 'unicode61'
            );

            CREATE TABLE IF NOT EXISTS code_samples (
                sample_id TEXT PRIMARY KEY,
                chunk_id TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                language TEXT NOT NULL,
                heading TEXT NOT NULL,
                code TEXT NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS code_samples_fts USING fts5(
                sample_id UNINDEXED,
                language UNINDEXED,
                heading,
                code,
                heading_ascii,
                tokenize = 'unicode61'
            );

            CREATE TABLE IF NOT EXISTS edges (
                source TEXT NOT NULL,
                target TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                PRIMARY KEY (source, target, relation_type)
            );
            """
        )
        self.conn.commit()

    def _load_stem_map_from_db(self) -> None:
        """Populate stem resolution map from existing persisted metadata rows."""
        self._stem_map.clear()
        stem_candidates: dict[str, list[str]] = {}
        rows = self.conn.execute("SELECT doc_id FROM metadata").fetchall()
        for row in rows:
            doc_id = str(row["doc_id"])
            stem_candidates.setdefault(Path(doc_id).stem.lower(), []).append(doc_id)
        for stem, matches in stem_candidates.items():
            self._stem_map[stem] = matches[0] if len(matches) == 1 else None

    def get_state(self, key: str) -> str | None:
        """Read a metadata state value from index_state."""
        row = self.conn.execute(
            "SELECT value FROM index_state WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row else None

    def needs_rebuild(self, dir_hash: str | None) -> bool:
        """Return True if the persisted DB is missing, outdated, or has a different dir_hash."""
        if not dir_hash:
            return True
        if self.get_state("schema_version") != self.SCHEMA_VERSION:
            return True
        return self.get_state("dir_hash") != dir_hash

    def _resolve_target(self, raw_target: str, all_doc_ids: set[str]) -> str:
        """Resolve short wikilink/frontmatter names (e.g. 'partition_rules') to full doc_id."""
        cleaned = raw_target.strip().replace("\\", "/")
        if "#" in cleaned:
            cleaned = cleaned.split("#", 1)[0].strip()
        if not cleaned:
            return ""
        if cleaned in all_doc_ids:
            return cleaned
        if f"{cleaned}.md" in all_doc_ids:
            return f"{cleaned}.md"

        stem = Path(cleaned).stem.lower()
        resolved = self._stem_map.get(stem)
        return resolved if resolved else cleaned

    def rebuild(self, data_dir: Path, dir_hash: str | None = None) -> None:
        """Scan knowledge_base/ and skills/ Markdown files and atomically rebuild all indexes."""
        self._init_schema()
        self.load_synonyms(data_dir)
        self._stem_map.clear()

        md_entries: list[tuple[str, str, Path]] = []
        stem_candidates: dict[str, list[str]] = {}

        for category in DATA_SUBDIRS:
            sub_dir = data_dir / category
            if not sub_dir.is_dir():
                continue
            for file_path in sorted(sub_dir.rglob("*.md")):
                doc_id = file_path.relative_to(data_dir).as_posix()
                md_entries.append((doc_id, category, file_path))
                stem_candidates.setdefault(file_path.stem.lower(), []).append(doc_id)

        all_doc_ids = {doc_id for doc_id, _, _ in md_entries}
        for stem, matches in stem_candidates.items():
            # Map only unique filename stems to avoid ambiguous resolution.
            self._stem_map[stem] = matches[0] if len(matches) == 1 else None

        pending_edges: list[tuple[str, str, str]] = []
        cur = self.conn.cursor()

        try:
            for tbl in (
                "metadata",
                "chunks",
                "chunks_fts",
                "code_samples",
                "code_samples_fts",
                "skills_fts",
                "edges",
            ):
                cur.execute(f"DELETE FROM {tbl}")

            for doc_id, category, file_path in md_entries:
                raw_text = file_path.read_text(encoding="utf-8-sig", errors="replace")
                meta, body = _parse_frontmatter(raw_text)

                title = str(meta.get("title") or file_path.stem).strip()
                summary = str(meta.get("summary") or "").strip()
                tags_list = _ensure_list(meta.get("tags"))
                tags_str = ", ".join(tags_list)
                extra_kw = _ensure_list(meta.get("keywords")) + _ensure_list(meta.get("aliases"))
                chunk_tags_list = list(dict.fromkeys(tags_list + extra_kw))
                chunk_tags_str = ", ".join(chunk_tags_list)

                if not summary:
                    for line in body.splitlines():
                        stripped = line.strip()
                        if stripped and not stripped.startswith("#") and not stripped.startswith("```"):
                            summary = _strip_wikilinks(stripped)[:200]
                            break

                when_to_use = " ".join(str(meta.get("when_to_use") or "").split())

                cur.execute(
                    """
                    INSERT INTO metadata (doc_id, category, title, summary, tags, raw_content, when_to_use, search_weight)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id,
                        category,
                        title,
                        summary,
                        tags_str,
                        raw_text,
                        when_to_use,
                        _parse_search_weight(meta.get("search_weight")),
                    ),
                )

                if category == "skills":
                    skill_name = file_path.stem
                    name_val = f"{skill_name} {skill_name.replace('-', ' ')}"
                    kw_val = ", ".join(chunk_tags_list)
                    cur.execute(
                        """
                        INSERT INTO skills_fts (doc_id, name, title, when_to_use, keywords, summary)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            doc_id,
                            name_val,
                            f"{title} {normalize_vi(title)}",
                            f"{when_to_use} {normalize_vi(when_to_use)}",
                            f"{kw_val} {normalize_vi(kw_val)}",
                            f"{summary} {normalize_vi(summary)}",
                        ),
                    )

                for rel_key in ("depends_on", "related_to"):
                    for target_raw in _ensure_list(meta.get(rel_key)):
                        pending_edges.append((doc_id, target_raw, rel_key))

                for wiki_target in WIKILINK_RE.findall(body):
                    pending_edges.append((doc_id, wiki_target, "mentions"))

                chunks, code_samples = _split_markdown_chunks(doc_id, category, title, tags_str, body)
                fts_tags_val = f"{chunk_tags_str} {normalize_vi(chunk_tags_str)}"
                for ch in chunks:
                    cur.execute(
                        """
                        INSERT INTO chunks (chunk_id, doc_id, chunk_index, category, doc_title, heading, tags, content)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ch.chunk_id,
                            ch.doc_id,
                            ch.chunk_index,
                            ch.category,
                            ch.doc_title,
                            ch.heading,
                            ch.tags,
                            ch.content,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO chunks_fts (chunk_id, doc_id, category, title, heading, tags, content, content_ascii)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ch.chunk_id,
                            ch.doc_id,
                            ch.category,
                            f"{ch.doc_title} {normalize_vi(ch.doc_title)}",
                            f"{ch.heading} {normalize_vi(ch.heading)}",
                            fts_tags_val,
                            ch.content,
                            normalize_vi(ch.content),
                        ),
                    )

                for sample in code_samples:
                    cur.execute(
                        """
                        INSERT INTO code_samples (sample_id, chunk_id, doc_id, language, heading, code)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (sample.sample_id, sample.chunk_id, sample.doc_id, sample.language, sample.heading, sample.code),
                    )
                    cur.execute(
                        """
                        INSERT INTO code_samples_fts (sample_id, language, heading, code, heading_ascii)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            sample.sample_id,
                            sample.language,
                            sample.heading,
                            sample.code,
                            normalize_vi(sample.heading),
                        ),
                    )

            for source, raw_target, rel_type in pending_edges:
                resolved_target = self._resolve_target(raw_target, all_doc_ids)
                if resolved_target and resolved_target != source:
                    cur.execute(
                        """
                        INSERT OR IGNORE INTO edges (source, target, relation_type)
                        VALUES (?, ?, ?)
                        """,
                        (source, resolved_target, rel_type),
                    )

            state_items = [
                ("schema_version", self.SCHEMA_VERSION),
                ("data_dir", str(data_dir)),
                ("dir_hash", dir_hash or ""),
                ("updated_at", str(int(time.time()))),
            ]
            cur.executemany(
                "INSERT OR REPLACE INTO index_state (key, value) VALUES (?, ?)",
                state_items,
            )
            self.conn.commit()
            if self.db_path_str != ":memory:":
                self.compact_wal()
        except Exception:
            self.conn.rollback()
            raise

    def resolve_doc_id(self, doc_id: str) -> str | None:
        """Resolve an exact doc_id or unique filename stem to a stored doc_id."""
        cleaned = doc_id.strip().replace("\\", "/")
        row = self.conn.execute(
            "SELECT doc_id FROM metadata WHERE doc_id = ?", (cleaned,)
        ).fetchone()
        if row:
            return str(row["doc_id"])

        stem = Path(cleaned).stem.lower()
        candidate = self._stem_map.get(stem)
        if candidate:
            return candidate
        return None

    def list_catalog(self, category: str | None = None, tag: str | None = None) -> list[dict[str, str]]:
        """List indexed documents and skills with optional category and tag filtering."""
        clauses: list[str] = []
        params: list[Any] = []
        if category:
            clauses.append("category = ?")
            params.append(category.strip())
        if tag:
            clauses.append("LOWER(tags) LIKE ?")
            params.append(f"%{tag.strip().lower()}%")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"""
            SELECT doc_id, category, title, summary, tags, when_to_use
            FROM metadata
            {where_sql}
            ORDER BY category, doc_id
            """,
            params,
        ).fetchall()
        items: list[dict[str, str]] = []
        for row in rows:
            item = dict(row)
            if item["category"] == "skills":
                item["name"] = Path(str(item["doc_id"])).stem
            elif not item.get("when_to_use"):
                # Knowledge docs rarely declare when_to_use; omit the empty key to keep output compact.
                item.pop("when_to_use", None)
            items.append(item)
        return items

    def listing_ids(self) -> set[str]:
        """Lookup listings (search_weight below 1): ranked low on purpose, read only for a raw lookup."""
        return {str(r[0]) for r in self.conn.execute("SELECT doc_id FROM metadata WHERE search_weight < 1.0")}

    def find_skills(self, task: str, limit: int = 3) -> list[dict[str, Any]]:
        """Rank skills for a free-text task description.

        Exact skill names (e.g. 'bravo-wizard-builder') win outright. Otherwise skills are ranked
        by BM25 over name/title/when_to_use/keywords/summary, blended with section-level evidence
        from the skill bodies, and scaled by how many query concepts each skill covers.
        """
        safe_limit = max(1, min(limit, 10))
        cleaned = task.strip()
        if not cleaned:
            return []

        skill_rows = {
            str(r["doc_id"]): r
            for r in self.conn.execute(
                """
                SELECT m.doc_id, m.title, m.summary, m.when_to_use, m.tags, COALESCE(f.keywords, '') AS keywords
                FROM metadata m LEFT JOIN skills_fts f ON f.doc_id = m.doc_id
                WHERE m.category = 'skills'
                """
            ).fetchall()
        }
        if not skill_rows:
            return []

        def _pack(doc_id: str, score: float, coverage: float, match: str) -> dict[str, Any]:
            row = skill_rows[doc_id]
            return {
                "name": Path(doc_id).stem,
                "doc_id": doc_id,
                "title": str(row["title"]),
                "when_to_use": str(row["when_to_use"]),
                "summary": str(row["summary"]),
                "score": round(score, 4),
                "coverage": round(coverage, 3),
                "match": match,
            }

        # 1) Exact skill name mentioned anywhere in the task text.
        lowered = cleaned.lower()
        named = [
            doc_id
            for doc_id in skill_rows
            if re.search(rf"(?<![a-z0-9-]){re.escape(Path(doc_id).stem.lower())}(?![a-z0-9-])", lowered)
        ]
        if named:
            return [_pack(doc_id, 1000.0, 1.0, "name") for doc_id in named[:safe_limit]]

        and_q, or_q, concept_groups, _ = _build_query_plan(
            cleaned,
            phrase_synonyms=self._phrase_synonyms,
            token_synonyms=self._token_synonyms,
        )
        if not or_q:
            return []

        scores: dict[str, float] = {}
        sql = """
            SELECT doc_id, bm25(skills_fts, 0.0, 4.0, 3.0, 6.0, 4.0, 2.0) AS raw_bm25
            FROM skills_fts
            WHERE skills_fts MATCH ?
            ORDER BY raw_bm25 ASC
            LIMIT 30
        """
        for row in self.conn.execute(sql, [or_q]).fetchall():
            scores[str(row["doc_id"])] = max(0.1, -float(row["raw_bm25"]))

        # Section-level evidence from skill bodies (best chunk per skill, damped).
        for hit in self.search_chunks(query=cleaned, category="skills", limit=15):
            did = str(hit["doc_id"])
            if did in skill_rows:
                scores[did] = scores.get(did, 0.0) + 0.35 * float(hit["score"])

        if not scores:
            return []

        total_concepts = max(1, len(concept_groups))
        padded_task = f" {' '.join(TOKEN_RE.findall(normalize_vi(cleaned)))} "
        ranked: list[dict[str, Any]] = []
        for doc_id, base in scores.items():
            if doc_id not in skill_rows:
                continue
            row = skill_rows[doc_id]
            profile = normalize_vi(
                " ".join(
                    [
                        Path(doc_id).stem.replace("-", " "),
                        str(row["title"]),
                        str(row["when_to_use"]),
                        str(row["summary"]),
                        str(row["tags"]),
                        str(row["keywords"]),
                    ]
                )
            )
            profile_tokens = set(TOKEN_RE.findall(profile))
            hits = sum(
                1
                for alts, is_tech in concept_groups
                if any(
                    (alt in profile_tokens) if (not is_tech and len(alt) <= 3) else (alt in profile)
                    for alt in alts
                )
            )
            coverage = hits / total_concepts
            # A curated multi-word keyword found verbatim in the task is strong evidence.
            phrases = {
                " ".join(TOKEN_RE.findall(normalize_vi(kw))) for kw in str(row["keywords"]).split(",")
            }
            phrase_hits = sum(1 for ph in phrases if " " in ph and f" {ph} " in padded_task)
            base += SKILL_PHRASE_BONUS * min(3, phrase_hits)
            ranked.append(_pack(doc_id, base * (0.3 + 0.7 * coverage), coverage, "search"))

        ranked.sort(key=lambda item: item["score"], reverse=True)
        return ranked[:safe_limit]

    def search_chunks(
        self,
        query: str,
        category: str | None = None,
        tag: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search at chunk granularity using FTS5 BM25, Vietnamese folding, and coverage reranking."""
        and_q, or_q, concept_groups, bigrams = _build_query_plan(
            query,
            phrase_synonyms=self._phrase_synonyms,
            token_synonyms=self._token_synonyms,
        )
        if not and_q:
            return []

        safe_limit = max(1, min(limit, 25))
        candidate_limit = max(safe_limit * 6, 30)

        extra_clauses: list[str] = []
        extra_params: list[Any] = []
        if category:
            extra_clauses.append("c.category = ?")
            extra_params.append(category.strip())
        if tag:
            extra_clauses.append("LOWER(chunks_fts.tags) LIKE ?")
            extra_params.append(f"%{tag.strip().lower()}%")

        extra_sql = f"AND {' AND '.join(extra_clauses)}" if extra_clauses else ""

        sql = f"""
            SELECT
                c.chunk_id,
                c.doc_id,
                c.category,
                c.doc_title AS title,
                c.heading,
                c.tags,
                chunks_fts.tags AS fts_tags,
                c.content,
                snippet(chunks_fts, 6, '', '', '...', 24) AS snippet,
                chunks_fts.rowid AS fts_rowid,
                m.search_weight AS search_weight,
                bm25(chunks_fts, 0.0, 0.0, 0.0, 2.5, 6.0, 3.0, 4.0, 3.5) AS raw_bm25
            FROM chunks_fts
            JOIN chunks c ON c.chunk_id = chunks_fts.chunk_id
            JOIN metadata m ON m.doc_id = c.doc_id
            WHERE chunks_fts MATCH ?
            AND (m.search_weight < 1.0) = ?
            {extra_sql}
            ORDER BY raw_bm25 ASC
            LIMIT ?
        """

        seen_ids: set[str] = set()
        candidates: list[sqlite3.Row] = []

        # Low-weight listings get their own candidate pool so they cannot crowd out explanatory docs.
        for low_weight in (0, 1):
            pool = 0
            for match_q in dict.fromkeys((and_q, or_q)):
                if pool >= candidate_limit:
                    break
                for row in self.conn.execute(
                    sql, [match_q, low_weight, *extra_params, candidate_limit]
                ).fetchall():
                    cid = str(row["chunk_id"])
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        candidates.append(row)
                        pool += 1

        if not candidates:
            return []

        doc_ids = list({str(row["doc_id"]) for row in candidates})
        placeholders = ",".join("?" for _ in doc_ids)
        doc_chunk_counts = {
            str(r["doc_id"]): int(r["cnt"])
            for r in self.conn.execute(
                f"SELECT doc_id, COUNT(*) AS cnt FROM chunks WHERE doc_id IN ({placeholders}) GROUP BY doc_id",
                doc_ids,
            ).fetchall()
        }

        total_concepts = max(1, len(concept_groups))
        reranked: list[dict[str, Any]] = []

        for row in candidates:
            bm25_pos = max(0.1, -float(row["raw_bm25"]))
            title_norm = normalize_vi(str(row["title"]))
            heading_norm = normalize_vi(str(row["heading"]))
            fts_tags_norm = normalize_vi(str(row["fts_tags"]))
            content_norm = normalize_vi(str(row["content"]))
            full_norm = f"{title_norm} {heading_norm} {fts_tags_norm} {content_norm}"

            full_token_list = TOKEN_RE.findall(full_norm)
            head_token_list = TOKEN_RE.findall(f"{title_norm} {heading_norm} {fts_tags_norm}")
            full_tokens = set(full_token_list)
            heading_tokens = set(TOKEN_RE.findall(heading_norm))
            full_padded = f" {' '.join(full_token_list)} "
            head_padded = f" {' '.join(head_token_list)} "

            concept_hits = 0
            heading_hits = 0
            exact_tech_hits = 0.0
            for alts, is_tech in concept_groups:
                short_non_tech = not is_tech
                in_full = any(
                    (alt in full_tokens if (short_non_tech and len(alt) <= 3) else alt in full_norm)
                    for alt in alts
                )
                in_head = any(
                    (alt in heading_tokens if (short_non_tech and len(alt) <= 3) else alt in heading_norm)
                    for alt in alts
                )
                if in_full:
                    concept_hits += 1
                if in_head:
                    heading_hits += 1
                if is_tech and any(alt in content_norm or alt in heading_norm for alt in alts):
                    max_hits = max(
                        (
                            content_norm.count(alt) + 2 * heading_norm.count(alt)
                            for alt in alts
                            if len(alt) >= 4 or is_tech
                        ),
                        default=1,
                    )
                    exact_tech_hits += 1.0 + 0.35 * min(3, max(0, max_hits - 1))

            phrase_body_hits = sum(1 for bg in bigrams if f" {bg} " in full_padded)
            phrase_head_hits = sum(1 for bg in bigrams if f" {bg} " in head_padded)

            coverage_ratio = concept_hits / total_concepts
            # Penalize very short intro stubs when the document has detailed subsections.
            is_short_stub = (
                len(str(row["content"])) < 150
                and doc_chunk_counts.get(str(row["doc_id"]), 1) > 1
            )
            stub_factor = 0.72 if is_short_stub else 1.0

            final_score = (
                (
                    bm25_pos
                    + 5.0 * heading_hits
                    + 4.0 * exact_tech_hits
                    + 4.5 * phrase_body_hits
                    + 5.5 * phrase_head_hits
                )
                * (0.25 + 0.75 * coverage_ratio)
                * stub_factor
                * float(row["search_weight"])
            )

            reranked.append(
                {
                    "chunk_id": str(row["chunk_id"]),
                    "doc_id": str(row["doc_id"]),
                    "category": str(row["category"]),
                    "title": str(row["title"]),
                    "heading": str(row["heading"]),
                    "tags": str(row["tags"]),
                    "snippet": str(row["snippet"]),
                    "score": round(final_score, 4),
                }
            )

        reranked.sort(key=lambda item: item["score"], reverse=True)
        # Cap chunks per document and repeated headings on pass 1 to maximize diversity.
        selected: list[dict[str, Any]] = []
        overflow: list[dict[str, Any]] = []
        doc_counts: dict[str, int] = {}
        heading_counts: dict[str, int] = {}
        for item in reranked:
            did = str(item["doc_id"])
            hkey = normalize_vi(str(item["heading"]))
            d_cnt = doc_counts.get(did, 0)
            h_cnt = heading_counts.get(hkey, 0)
            if d_cnt < 2 and h_cnt < 1:
                selected.append(item)
                doc_counts[did] = d_cnt + 1
                heading_counts[hkey] = h_cnt + 1
            else:
                overflow.append(item)
            if len(selected) >= safe_limit:
                break
        if len(selected) < safe_limit and overflow:
            selected.extend(overflow[: safe_limit - len(selected)])
        if selected:
            # The best hit gets a longer excerpt (64 tokens is the FTS5 maximum): enough to judge it.
            row = self.conn.execute(
                "SELECT snippet(chunks_fts, 6, '', '', '...', 64) FROM chunks_fts WHERE chunks_fts MATCH ? AND rowid = ?",
                (or_q or and_q, next(r["fts_rowid"] for r in candidates if r["chunk_id"] == selected[0]["chunk_id"])),
            ).fetchone()
            if row and row[0]:
                selected[0]["snippet"] = str(row[0])
        return selected[:safe_limit]

    def table_columns(self, query: str, limit: int = 2) -> list[dict[str, str]]:
        """Column lists of the tables named exactly in the query, in the order they are named.

        Reads the ``- Cột:`` line of listing sections headed ``### <table>`` or ``### <table> — <title>``.
        Listings (search_weight < 1) rank low, so a normal search rarely shows them.
        """
        names = list(dict.fromkeys(t.lower() for t in TOKEN_RE.findall(query) if _is_technical_token(t)))
        if not names:
            return []
        rows = self.conn.execute(
            f"""
            SELECT * FROM (
                SELECT c.chunk_id, c.heading, c.content,
                       LOWER(TRIM(substr(c.heading, 1, instr(c.heading || ' — ', ' — ') - 1))) AS name
                FROM chunks c JOIN metadata m ON m.doc_id = c.doc_id
                WHERE m.search_weight < 1.0
            ) WHERE name IN ({",".join("?" for _ in names)})
            """,
            names,
        ).fetchall()
        found: dict[str, dict[str, str]] = {}
        for row in rows:
            if match := COLUMNS_RE.search(str(row["content"])):
                found.setdefault(
                    str(row["name"]),
                    {"chunk_id": str(row["chunk_id"]), "table": str(row["heading"]), "columns": match.group(1)},
                )
        return [found[n] for n in names if n in found][:limit]

    def search_fts(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Alias returning document/chunk matches for backward compatibility."""
        return self.search_chunks(query=query, limit=limit)

    def get_chunk(self, chunk_id: str, context: int = 0) -> dict[str, Any] | None:
        """Retrieve a specific chunk by ID with optional neighboring chunks (context=0..3)."""
        target = self.conn.execute(
            """
            SELECT chunk_id, doc_id, chunk_index, category, doc_title, heading, tags, content
            FROM chunks
            WHERE chunk_id = ?
            """,
            (chunk_id.strip(),),
        ).fetchone()
        if not target:
            return None

        ctx = max(0, min(context, 3))
        idx = int(target["chunk_index"])
        neighbors = self.conn.execute(
            """
            SELECT chunk_id, chunk_index, heading, content
            FROM chunks
            WHERE doc_id = ? AND chunk_index BETWEEN ? AND ?
            ORDER BY chunk_index ASC
            """,
            (target["doc_id"], idx - ctx, idx + ctx),
        ).fetchall()

        combined_content = "\n\n".join(str(row["content"]) for row in neighbors)
        return {
            "chunk_id": str(target["chunk_id"]),
            "doc_id": str(target["doc_id"]),
            "category": str(target["category"]),
            "doc_title": str(target["doc_title"]),
            "heading": str(target["heading"]),
            "tags": str(target["tags"]),
            "context_range": [int(neighbors[0]["chunk_index"]), int(neighbors[-1]["chunk_index"])],
            "content": combined_content,
        }

    def read_document(self, doc_id: str) -> str | None:
        """Return full raw Markdown content for a doc_id or unique filename stem."""
        resolved = self.resolve_doc_id(doc_id)
        if not resolved:
            return None
        row = self.conn.execute(
            "SELECT raw_content FROM metadata WHERE doc_id = ?", (resolved,)
        ).fetchone()
        return str(row["raw_content"]) if row else None

    def search_code_examples(
        self,
        query: str,
        lang: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Find fenced code blocks (SQL, XML, PowerShell, Python).

        Blocks that contain the words come from the code index. Blocks of the sections that best
        answer the question come from the section index, which ranks everyday wording far better.
        Both rankings are merged by reciprocal rank.
        """
        and_q, or_q = _build_fts_queries(
            query,
            phrase_synonyms=self._phrase_synonyms,
            token_synonyms=self._token_synonyms,
        )
        if not and_q:
            return []

        safe_limit = max(1, min(limit, 20))
        lang_clause = "AND LOWER(cs.language) = ?" if lang else ""
        lang_params = [lang.strip().lower()] if lang else []

        sql = f"""
            SELECT
                cs.sample_id,
                cs.chunk_id,
                cs.doc_id,
                cs.language,
                cs.heading,
                cs.code,
                bm25(code_samples_fts, 0.0, 0.0, 5.0, 3.0, 2.0) AS score
            FROM code_samples_fts
            JOIN code_samples cs ON cs.sample_id = code_samples_fts.sample_id
            WHERE code_samples_fts MATCH ?
            {lang_clause}
            ORDER BY score ASC
            LIMIT ?
        """

        exact = self.conn.execute(sql, [and_q, *lang_params, 20]).fetchall()
        # The any-word fallback matches almost everything; it only helps when nothing better exists.
        items: dict[str, dict[str, Any]] = {}
        scores: dict[str, float] = {}

        def _add(row: Any, rank: int) -> None:
            sid = str(row["sample_id"])
            items.setdefault(sid, {k: row[k] for k in row.keys() if k != "score"})
            weight = 0.4 if str(row["language"]) == "text" else 1.0  # diagrams, untagged blocks
            scores[sid] = scores.get(sid, 0.0) + weight / (10 + rank)

        for rank, row in enumerate(exact):
            _add(row, rank)
        for rank, hit in enumerate(self.search_chunks(query, limit=10)):
            for row in self.conn.execute(
                f"""
                SELECT cs.sample_id, cs.chunk_id, cs.doc_id, cs.language, cs.heading, cs.code
                FROM code_samples cs WHERE cs.chunk_id = ? {lang_clause} ORDER BY cs.sample_id
                """,
                [hit["chunk_id"], *lang_params],
            ):
                _add(row, rank)
        if not items and or_q != and_q:
            for rank, row in enumerate(self.conn.execute(sql, [or_q, *lang_params, safe_limit])):
                _add(row, rank)

        order = sorted(items, key=lambda sid: (-scores[sid], sid))[:safe_limit]
        return [{**items[sid], "score": round(scores[sid], 4)} for sid in order]

    def related_docs(self, doc_id: str, max_depth: int = 1) -> list[dict[str, Any]]:
        """Linked documents, strongest link first: depends_on, related_to, mentions, then backlinks."""
        start = self.resolve_doc_id(doc_id)
        if not start:
            return []
        rank = {"depends_on": 0, "related_to": 1, "mentions": 2}
        links: dict[str, list[tuple[int, str, str]]] = {}
        for row in self.conn.execute("SELECT source, target, relation_type FROM edges"):
            source, target, relation = str(row[0]), str(row[1]), str(row[2])
            links.setdefault(source, []).append((rank.get(relation, 2), relation, target))
            links.setdefault(target, []).append((rank.get(relation, 2) + 3, f"{relation} (from it)", source))
        docs = {
            str(r["doc_id"]): r
            for r in self.conn.execute("SELECT doc_id, title, category, summary FROM metadata")
        }
        seen = {start}
        frontier = [start]
        found: list[dict[str, Any]] = []
        for hop in range(1, max(1, min(max_depth, 4)) + 1):
            best: dict[str, tuple[int, str]] = {}
            count: dict[str, int] = {}
            for node in frontier:
                for weight, relation, other in links.get(node, []):
                    if other in seen or other not in docs:
                        continue
                    count[other] = count.get(other, 0) + 1
                    if other not in best or weight < best[other][0]:
                        best[other] = (weight, relation)
            frontier = sorted(best, key=lambda d: (best[d][0], -count[d], d))
            seen.update(frontier)
            found.extend(
                {
                    "doc_id": d,
                    "title": str(docs[d]["title"]),
                    "category": str(docs[d]["category"]),
                    "summary": str(docs[d]["summary"] or ""),
                    "link": best[d][1],
                    "hops": hop,
                }
                for d in frontier
            )
        return found

    def get_graph_neighbors(self, doc_id: str, max_depth: int = 2) -> list[dict[str, Any]]:
        """Traverse outgoing and incoming knowledge graph links using a SQLite Recursive CTE."""
        resolved_start = self.resolve_doc_id(doc_id)
        if not resolved_start:
            return []

        depth_limit = max(1, min(max_depth, 4))
        rows = self.conn.execute(
            """
            WITH RECURSIVE graph_walk(node, hops, path, rel_path) AS (
                SELECT
                    ? AS node,
                    0 AS hops,
                    '|' || ? || '|' AS path,
                    ? AS rel_path
                UNION ALL
                SELECT
                    e_next.next_node,
                    gw.hops + 1,
                    gw.path || e_next.next_node || '|',
                    gw.rel_path || ' --[' || e_next.rel_label || ']--> ' || e_next.next_node
                FROM graph_walk gw
                JOIN (
                    SELECT source AS from_node, target AS next_node, relation_type AS rel_label FROM edges
                    UNION ALL
                    SELECT target AS from_node, source AS next_node, 'referenced_by:' || relation_type AS rel_label FROM edges
                ) e_next ON e_next.from_node = gw.node
                WHERE gw.hops < ?
                  AND instr(gw.path, '|' || e_next.next_node || '|') = 0
            )
            SELECT
                gw.node AS related_doc,
                MIN(gw.hops) AS hops,
                MIN(gw.rel_path) AS relationship_path,
                COALESCE(m.title, gw.node) AS title,
                COALESCE(m.category, 'external') AS category,
                COALESCE(m.summary, '') AS summary
            FROM graph_walk gw
            LEFT JOIN metadata m ON m.doc_id = gw.node
            WHERE gw.hops > 0
            GROUP BY gw.node, m.title, m.category, m.summary
            ORDER BY hops ASC, related_doc ASC
            """,
            (resolved_start, resolved_start, resolved_start, depth_limit),
        ).fetchall()
        return [dict(row) for row in rows]
