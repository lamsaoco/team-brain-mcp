"""Compare object names and SQL examples in knowledge_base/ and skills/ with a PostgreSQL schema.

Reports (1) functions/tables/views named in the docs that the database does not have and
(2) columns used in ```sql blocks that the referenced tables do not have. Read-only.

Two ways to get the schema:
  a) Snapshot: run the query from --print-sql with any read-only client (e.g. the postgres MCP),
     save the result to a file, then: python scripts/check_kb_db.py --snapshot schema.json
  b) Direct: set KB_CHECK_DSN, then: uv run --with "psycopg[binary]" python scripts/check_kb_db.py

It also lists "Hiện trạng (dd/mm/yyyy)" headings (facts that change over time, such as "no function yet")
older than --stale-days, and files whose frontmatter last_verified is older than --verified-days. --stale-only runs just this check and needs no database.

Known names to skip (old or sample names) go in knowledge_base/.check_ignore.txt, one per line.
Exit code: 0 = clean, 1 = findings, 2 = could not run. SQL checking is a heuristic: review each finding.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

DEFAULT_NAME_REGEX = r"(?:ufn|usp)_[A-Za-z0-9_]{4,}|v?b(?:00|08|09|10|20|30)[A-Za-z][A-Za-z0-9_]{2,}"
DEFAULT_SCHEMAS = "dbo,sys,bs,public"
# Child partitions are left out of the snapshot: b30abc_a01, b30abc_a01_2026, b30abc_a01_202612.
PARTITION_SUFFIX_RE = re.compile(r"_[a-z]\d{2}(?:_\d{4,6})?$")
STATUS_RE = re.compile(r"^#{2,6}\s.*?\b(?:Hiện trạng|Current status)\s*\((\d{2}/\d{2}/\d{4})\)", re.I | re.M)
IGNORE_FILE = ".check_ignore.txt"

SQL_BLOCK_RE = re.compile(r"```sql[^\n]*\n(.*?)```", re.S | re.I)
SQL_WORDS = frozenset(
    """select from where and or not in is null as on join left right inner outer full cross lateral group by
    order having limit offset distinct case when then else end true false between like ilike union all exists
    with values insert into update set delete returning begin commit rollback local desc asc filter over
    partition rows interval date timestamp text int integer bigint smallint varchar numeric boolean bytea
    any array nulls last first current_date current_timestamp extract epoch only using for recursive
    materialized ordinality within explain analyze buffers verbose""".split()
)


def snapshot_sql(schemas: str) -> str:
    """Return one read-only query that yields {"names": [...], "columns": {table: "a,b,c"}}."""
    parts = [s.strip() for s in schemas.split(",") if s.strip()]
    if not parts or not all(re.fullmatch(r"\w+", s) for s in parts):
        raise ValueError(f"Invalid schema list: {schemas!r}")
    listed = ", ".join(f"'{s}'" for s in parts)
    rels = f"s.nspname IN ({listed}) AND c.relkind IN ('r','p','v','m','f') AND NOT c.relispartition"
    return f"""SELECT json_build_object(
  'names', (SELECT json_agg(DISTINCT n) FROM (
      SELECT p.proname::text AS n FROM pg_proc p JOIN pg_namespace s ON s.oid = p.pronamespace
      WHERE s.nspname IN ({listed})
      UNION ALL SELECT c.relname FROM pg_class c JOIN pg_namespace s ON s.oid = c.relnamespace
        WHERE ({rels}) OR (s.nspname IN ({listed}) AND c.relkind = 'S')
      UNION ALL SELECT t.tgname FROM pg_trigger t WHERE NOT t.tgisinternal AND t.tgparentid = 0) x),
  'columns', (SELECT json_object_agg(t, c) FROM (
      SELECT c.relname AS t, string_agg(a.attname, ',' ORDER BY a.attnum) AS c
      FROM pg_class c JOIN pg_namespace s ON s.oid = c.relnamespace
      JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
      WHERE {rels} GROUP BY c.relname) y))::text AS snapshot"""


def _find_snapshot(value: Any) -> dict[str, Any] | None:
    """Locate the snapshot dict inside plain JSON or a saved MCP execute_sql result."""
    if isinstance(value, dict):
        if "names" in value and "columns" in value:
            return value
        return next((s for v in value.values() if (s := _find_snapshot(v))), None)
    if isinstance(value, list):
        return next((s for v in value if (s := _find_snapshot(v))), None)
    if isinstance(value, str) and "names" in value:
        for parse in (json.loads, ast.literal_eval):
            try:
                return _find_snapshot(parse(value))
            except (ValueError, SyntaxError):
                continue
    return None


def load_snapshot(path: Path) -> dict[str, Any]:
    snap = _find_snapshot(path.read_text(encoding="utf-8-sig"))
    if snap is None:
        raise ValueError(f"No schema snapshot found in {path}")
    return snap


def fetch_snapshot(dsn: str, schemas: str) -> dict[str, Any]:
    try:
        import psycopg
    except ImportError as exc:
        raise ValueError('psycopg is missing: uv run --with "psycopg[binary]" python scripts/check_kb_db.py') from exc
    try:
        with psycopg.connect(dsn, options="-c default_transaction_read_only=on") as conn:
            row = conn.execute(snapshot_sql(schemas)).fetchone()
    except psycopg.Error as exc:
        # The driver message can contain connection details; report only the error type.
        raise ValueError(f"Database query failed ({type(exc).__name__}). Check KB_CHECK_DSN.") from None
    return json.loads(row[0])


def _statement_problems(stmt: str, cols: dict[str, set[str]], names: set[str]) -> list[str]:
    """Return unknown columns of one SELECT (comments and string literals already removed)."""
    refs = re.findall(
        r"\b(?:from|join)\s+(?:only\s+)?(?:\w+\.)?([A-Za-z_]\w*)\b(?!\s*[.(])(?:\s+(?:as\s+)?([A-Za-z_]\w*))?", stmt, re.I
    )
    tables = {t.lower() for t, _ in refs if t.lower() in cols}
    if not tables:
        return []
    alias_of: dict[str, set[str]] = defaultdict(set)
    for tbl, alias in refs:
        if tbl.lower() in cols:
            alias_of[tbl.lower()].add(tbl.lower())
        if alias and alias.lower() not in SQL_WORDS:
            alias_of[alias.lower()].add(tbl.lower())
    bad: set[str] = set()
    for alias, col in re.findall(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)", stmt):
        owners = alias_of.get(alias.lower())
        if owners and all(o in cols and col.lower() not in cols[o] for o in owners):
            bad.add(f"{alias}.{col}")
    # Bare columns are only decidable for a simple SELECT where every source is a known table.
    simple = len(re.findall(r"\bselect\b", stmt, re.I)) == 1 and all(t.lower() in cols for t, _ in refs)
    if simple and not re.search(r"\b(?:from|join)\s+(?:\w+\.)?\w+\s*\(|\b(?:from|join|lateral)\s*\(", stmt, re.I):
        allowed = set().union(*(cols[t] for t in tables)) | names | set(alias_of) | SQL_WORDS
        allowed |= {a.lower() for a in re.findall(r"\bas\s+([A-Za-z_]\w*)", stmt, re.I)}
        allowed |= {a.lower() for a in re.findall(r"\)\s+([A-Za-z_]\w*)", stmt)}
        for word in re.findall(r"(?<![\w.:<$])([A-Za-z_]\w*)(?!\w|\s*[.(]|>)", stmt):
            if word.lower() not in allowed:
                bad.add(word)
    return sorted(bad)


def stale_sections(data_dir: Path, max_days: int, today: date | None = None) -> list[str]:
    """Return dated status headings that are older than max_days or have an invalid date."""
    today = today or date.today()
    found: list[tuple[int, str]] = []
    for sub in ("knowledge_base", "skills"):
        for path in sorted((data_dir / sub).rglob("*.md")):
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for match in STATUS_RE.finditer(text):
                where = f"{path.relative_to(data_dir).as_posix()}:{text.count(chr(10), 0, match.start()) + 1}"
                heading = match.group(0).lstrip("# ")
                try:
                    age = (today - datetime.strptime(match.group(1), "%d/%m/%Y").date()).days
                except ValueError:
                    found.append((10**6, f"{where}: {heading} - invalid date"))
                    continue
                if age > max_days:
                    found.append((age, f"{where}: {heading} - {age} days old"))
    return [text for _, text in sorted(found, key=lambda item: -item[0])]


def old_verified(data_dir: Path, max_days: int, today: date | None = None) -> tuple[list[str], int]:
    """Return knowledge_base files with an old or invalid last_verified, and how many files have none."""
    today = today or date.today()
    found: list[tuple[int, str]] = []
    missing = 0
    for path in sorted((data_dir / "knowledge_base").rglob("*.md")):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        front = re.match(r"---\n(.*?)\n---", text, re.S)
        match = re.search(r"^last_verified:[ \t]*[\"']?([^\"'\s]+)", front.group(1), re.M) if front else None
        if not match:
            missing += 1
            continue
        where = path.relative_to(data_dir).as_posix()
        try:
            age = (today - date.fromisoformat(match.group(1))).days
        except ValueError:
            found.append((10**6, f"{where}: last_verified {match.group(1)} - invalid date"))
            continue
        if age > max_days:
            found.append((age, f"{where}: last_verified {match.group(1)} - {age} days old"))
    return [text for _, text in sorted(found, key=lambda item: -item[0])], missing


def check(data_dir: Path, snapshot: dict[str, Any], name_regex: str = DEFAULT_NAME_REGEX) -> dict[str, list[str]]:
    """Return {"missing_names": [...], "bad_columns": [...]} with file:line locations."""
    names = {str(n).lower() for n in snapshot["names"] or []}
    cols = {t.lower(): set(c.lower().split(",")) for t, c in (snapshot["columns"] or {}).items()}
    if not names or not cols:
        raise ValueError("The schema snapshot is empty.")
    ignore_path = data_dir / "knowledge_base" / IGNORE_FILE
    ignored: set[str] = set()
    if ignore_path.is_file():
        for line in ignore_path.read_text(encoding="utf-8-sig").splitlines():
            ignored.add(line.split("#", 1)[0].strip().lower())

    # Skip wildcards and prefixes such as ufn_abc_*, b30abc<Type>, usp_abc_{x}.
    name_re = re.compile(rf"(?<![A-Za-z0-9_])({name_regex})(?![A-Za-z0-9_*<{{\[])", re.I)
    missing: dict[str, list[str]] = defaultdict(list)
    bad_columns: list[str] = []
    files = [f for sub in ("knowledge_base", "skills") for f in sorted((data_dir / sub).rglob("*.md"))]
    if not files:
        raise ValueError(f"No Markdown files under {data_dir}")
    for path in files:
        rel = path.relative_to(data_dir).as_posix()
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for num, line in enumerate(text.splitlines(), 1):
            for match in name_re.finditer(line):
                name = match.group(1).lower()
                if name in names or name in ignored or name.endswith("_"):
                    continue
                if PARTITION_SUFFIX_RE.sub("", name) in names:
                    continue
                missing[name].append(f"{rel}:{num}")
        for block in SQL_BLOCK_RE.finditer(text):
            # Blank out comments and literals but keep newlines so line numbers stay right.
            sql = re.sub(
                r"--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'",
                lambda m: "''" + "\n" * m.group(0).count("\n") if m.group(0)[0] == "'" else "\n" * m.group(0).count("\n"),
                block.group(1),
                flags=re.S,
            )
            offset = 0
            for stmt in sql.split(";"):
                lead = len(stmt) - len(stmt.lstrip())
                num = text.count("\n", 0, block.start(1)) + sql.count("\n", 0, offset + lead) + 1
                offset += len(stmt) + 1
                problems = [p for p in _statement_problems(stmt, cols, names) if p.lower() not in ignored]
                if problems:
                    bad_columns.append(f"{rel}:{num}: {', '.join(problems)}")
    return {
        "missing_names": [f"{n}: {', '.join(dict.fromkeys(locs))}" for n, locs in sorted(missing.items())],
        "bad_columns": bad_columns,
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--snapshot", type=Path, help="Saved result of the --print-sql query.")
    parser.add_argument("--schemas", default=DEFAULT_SCHEMAS, help=f"Default: {DEFAULT_SCHEMAS}")
    parser.add_argument("--name-regex", default=DEFAULT_NAME_REGEX, help="Which identifiers count as DB objects.")
    parser.add_argument("--print-sql", action="store_true", help="Print the snapshot query and exit.")
    parser.add_argument("--stale-days", type=int, default=30, help="Report dated status sections older than this (30).")
    parser.add_argument("--verified-days", type=int, default=90, help="Report last_verified older than this (90).")
    parser.add_argument("--stale-only", action="store_true", help="Only check dates; no database needed.")
    args = parser.parse_args(argv)
    try:
        if args.print_sql:
            print(snapshot_sql(args.schemas))
            return 0
        stale = stale_sections(args.data_dir, args.stale_days)
        old_docs, undated = old_verified(args.data_dir, args.verified_days)
        if args.stale_only:
            snapshot = None
        elif args.snapshot:
            snapshot = load_snapshot(args.snapshot)
        elif os.environ.get("KB_CHECK_DSN"):
            snapshot = fetch_snapshot(os.environ["KB_CHECK_DSN"], args.schemas)
        else:
            parser.error("pass --snapshot FILE or set KB_CHECK_DSN")
        result = check(args.data_dir, snapshot, args.name_regex) if snapshot is not None else {}
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    result["stale"] = stale
    result["old_docs"] = old_docs
    for title, key in (
        ("Names not in the database", "missing_names"),
        ("Unknown columns in SQL examples", "bad_columns"),
        (f"Status sections older than {args.stale_days} days (verify again, then update the date)", "stale"),
        (f"Files with last_verified older than {args.verified_days} days", "old_docs"),
    ):
        if key not in result:
            continue
        print(f"{title}: {len(result[key])}")
        for item in result[key]:
            print(f"  {item}")
    print(f"Files without last_verified (information only): {undated}")
    return 1 if any(result.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
