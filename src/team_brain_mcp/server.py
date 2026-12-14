"""MCP server entry point exposing chunked search, code search, skill routing, and GraphRAG tools."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]
    TransportSecuritySettings = None  # type: ignore[assignment,misc]

from team_brain_mcp import layout_tools
from team_brain_mcp.indexer import Indexer
from team_brain_mcp.sync import get_default_syncer, reset_default_syncer

# Loaded into the agent's system prompt on every session, even when tools are deferred.
# Keep it imperative and short (~1.5k chars); update the skill map when skills are added.
SERVER_INSTRUCTIONS = """\
TeamBrain = the team's verified knowledge base and skills for BRAVO 10R2 (PostgreSQL, Layout XML, Wizard, vouchers, tax). Prefer it over memory or guesses.
MANDATORY:
1. Before ANY BRAVO 10R2 work (write/review SQL or PL/pgSQL, table/view/partition DDL, Layout XML, Wizard, report, test data, test report, release scripts, solution plan) call get_skill(task="<one-line task>") and follow the returned skill. Tell the user which skill you applied.
2. Before answering about BRAVO tables, columns, views, procedures, layouts or business rules, call search_knowledge, then get_chunk / read_document; SQL or XML snippets via search_code_examples; linked docs via get_related.
3. Only after that, verify against the live database or other tools.
4. When you confirm new knowledge, apply skill bravo-kb-curator.
5. If a result carries recommended_skill, load it with get_skill before continuing.
6. Layout work: use the tools, do not hand-write unzip/zip/INSERT code. layout_decode (read b00layoutdata), layout_lint (after every edit), layout_encode, gen_registration_sql (new command + new layouts, UP/REVERT), find_layout_examples (real patterns from ~2,700 live layouts).
Skill map (get_skill also picks automatically):
plan/impact analysis -> bravo-solution-architect | write/review SQL -> bravo-sql-coder-reviewer | table/column/view/partition -> bravo-schema-partition-builder | layout XML -> bravo-layout-xml-roundtrip | wizard -> bravo-wizard-builder | report REP*/refcursor -> bravo-report-builder | USPCaller (Mode=UspCaller) -> bravo-uspcaller-builder | Explorer/Editor screen -> bravo-explorer-editor-builder | register command/menu/layout -> bravo-function-registration | test data -> bravo-testdata-generator | self-test on read-only DB -> bravo-pg-readonly-simulator | debug/slow query -> bravo-pg-debugger | compare with DB before overwrite -> bravo-schema-diff-auditor | release packaging -> bravo-upgrade-script-packager | test result report -> bravo-test-delivery-format"""

mcp = MCPServer(name="TeamBrainMCP", instructions=SERVER_INSTRUCTIONS)

_indexer: Indexer | None = None
_index_lock = threading.Lock()
_usage_lock = threading.Lock()

_FALSY = {"0", "off", "false", "no"}

# A search hit only recommends a skill when the skill covers most query concepts.
_RECOMMEND_MIN_COVERAGE = 0.6


def _is_dir_writable(directory: Path) -> bool:
    """Return True if a directory can be created and written to safely."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _resolve_db_path(active_dir: Path) -> Path | str:
    """Resolve the SQLite file path, falling back to local cache for UNC/read-only paths."""
    env_db = os.environ.get("KB_DB_PATH", "").strip()
    if env_db == ":memory:":
        return ":memory:"
    if env_db:
        return Path(env_db).expanduser().resolve()

    raw_str = str(active_dir)
    local_fallback = (
        Path.home()
        / ".cache"
        / "team-brain-mcp"
        / hashlib.md5(raw_str.encode("utf-8")).hexdigest()[:12]
        / "team_brain.db"
    )
    # SQLite WAL mode is unsafe over SMB/UNC shares and fails on read-only folders.
    if raw_str.startswith("\\\\") or raw_str.startswith("//"):
        return local_fallback

    preferred_cache = active_dir / ".cache"
    if _is_dir_writable(preferred_cache):
        return preferred_cache / "team_brain.db"
    return local_fallback


def _ensure_data_dirs(active_dir: Path) -> None:
    """Auto-create empty knowledge_base/ and skills/ folders on writable local setups."""
    raw_str = str(active_dir)
    if raw_str.startswith("\\\\") or raw_str.startswith("//"):
        return
    for sub in ("knowledge_base", "skills"):
        try:
            (active_dir / sub).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


def _get_indexer() -> Indexer:
    """Return the active Indexer instance, ensuring it is initialized."""
    _ensure_fresh_index()
    assert _indexer is not None
    return _indexer


def _ensure_fresh_index(force: bool = False) -> None:
    """Sync the active data directory and rebuild the persistent SQLite DB only when changed."""
    global _indexer
    with _index_lock:
        syncer = get_default_syncer()
        active_dir, sync_changed = syncer.sync(force=force)
        _ensure_data_dirs(active_dir)
        current_hash = syncer.last_hash

        target_db = _resolve_db_path(active_dir)
        target_db_str = ":memory:" if target_db == ":memory:" else str(target_db)
        if _indexer is None or _indexer.db_path_str != target_db_str:
            if _indexer is not None:
                _indexer.close()
            _indexer = Indexer(db_path=target_db)

        # A fresh Indexer on an outdated schema must rebuild even when files are unchanged.
        if (sync_changed or force or _indexer.get_state("schema_version") != Indexer.SCHEMA_VERSION) and (
            _indexer.needs_rebuild(current_hash)
        ):
            _indexer.rebuild(active_dir, dir_hash=current_hash)


def _start_background_sync(interval_seconds: float) -> threading.Event | None:
    """Start a daemon thread that periodically refreshes the persistent SQLite DB on file changes."""
    if interval_seconds <= 0:
        return None
    stop_event = threading.Event()

    def _worker() -> None:
        while not stop_event.wait(interval_seconds):
            try:
                _ensure_fresh_index(force=False)
            except Exception:
                # Never crash background sync on transient filesystem or network errors.
                pass

    thread = threading.Thread(target=_worker, name="team-brain-bg-sync", daemon=True)
    thread.start()
    return stop_event


# ---------------------------------------------------------------------------
# Usage log: one JSON line per tool call, to measure which tools/skills agents use.
# KB_USAGE_LOG=0 disables it; KB_USAGE_LOG=<path> overrides the default
# <db dir>/usage_log.jsonl. Only tool names and query/doc identifiers are recorded.
# ---------------------------------------------------------------------------


def _usage_log_path() -> Path | None:
    raw = os.environ.get("KB_USAGE_LOG", "").strip()
    if raw.lower() in _FALSY:
        return None
    if raw:
        return Path(raw).expanduser()
    if _indexer is None or _indexer.db_path_str == ":memory:":
        return None
    return Path(_indexer.db_path_str).parent / "usage_log.jsonl"


def _log_usage(tool: str, **fields: Any) -> None:
    try:
        path = _usage_log_path()
        if path is None:
            return
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "tool": tool}
        record.update({k: v for k, v in fields.items() if v not in (None, "", [])})
        line = json.dumps(record, ensure_ascii=False)
        with _usage_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except Exception:
        # Logging must never break a tool call.
        pass


def _recommend_skill(idx: Indexer, query: str) -> dict[str, str] | None:
    """Return a compact skill hint when a skill clearly matches the query."""
    try:
        top = idx.find_skills(query, limit=1)
    except Exception:
        return None
    if not top:
        return None
    best = top[0]
    if best["match"] != "name" and best["coverage"] < _RECOMMEND_MIN_COVERAGE:
        return None
    return {
        "name": best["name"],
        "when_to_use": best["when_to_use"],
        "next_step": f"get_skill(task='{best['name']}')",
    }


@mcp.tool()
def get_skill(task: str) -> str:
    """Pick the team skill that fits a task and return its full step-by-step instructions.

    Use this BEFORE starting any BRAVO 10R2 task: writing or reviewing SQL/PL/pgSQL, creating
    tables/views/partitions, editing Layout XML, building a Wizard or report, generating test data,
    reporting test results, packaging release scripts, or planning a solution. Follow the returned
    skill. Pass an exact skill name (e.g. 'bravo-wizard-builder') to load that skill directly.

    Args:
        task: One-line description of what you are about to do (Vietnamese or English),
            or an exact skill name.
    """
    idx = _get_indexer()
    matches = idx.find_skills(task, limit=3)
    _log_usage("get_skill", task=task, picked=[m["name"] for m in matches])
    if not matches:
        catalog = [
            {"name": item["name"], "when_to_use": item.get("when_to_use", "")}
            for item in idx.list_catalog(category="skills")
        ]
        return json.dumps(
            {
                "task": task,
                "selected": None,
                "hint": "No skill matched. Pick one from 'skills' by when_to_use and call get_skill(task='<name>').",
                "skills": catalog,
            },
            ensure_ascii=False,
            indent=2,
        )

    top = matches[0]
    content = idx.read_document(top["doc_id"]) or ""
    others = [
        m for m in matches[1:] if top["match"] != "name" and m["score"] >= 0.4 * top["score"]
    ]
    related_docs = [
        n
        for n in idx.get_graph_neighbors(top["doc_id"], max_depth=1)
        if n.get("category") == "knowledge_base"
    ][:8]

    lines = [
        f"# Skill selected: {top['name']}",
        f"- when_to_use: {top['when_to_use'] or top['summary']}",
        f"- matched_by: {top['match']} (coverage {top['coverage']})",
    ]
    if others:
        lines.append("- other candidates (load with get_skill(task='<name>') if they fit better):")
        lines.extend(f"  - {m['name']}: {m['when_to_use'] or m['summary']}" for m in others)
    if related_docs:
        lines.append("- knowledge docs this skill relies on (read_document / get_chunk as needed):")
        lines.extend(f"  - {n['related_doc']}: {n['title']}" for n in related_docs)
    lines.extend(["", "---", "", content])
    return "\n".join(lines)


@mcp.tool()
def list_catalog(category: str | None = None, tag: str | None = None) -> str:
    """List knowledge documents and skills with summaries (skills also show name and when_to_use).

    Use when you need an overview of what the team knowledge base covers, or to browse skills
    by when_to_use. To apply a skill for a task, call get_skill instead.

    Args:
        category: Optional filter ('knowledge_base' or 'skills').
        tag: Optional tag substring filter (e.g. 'partition', 'layout', 'testing').
    """
    _log_usage("list_catalog", category=category, tag=tag)
    items = _get_indexer().list_catalog(category=category, tag=tag)
    if not items:
        return json.dumps(
            {
                "count": 0,
                "items": [],
                "hint": "No matching documents. Try calling list_catalog() without filters.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2)


@mcp.tool()
def search_knowledge(
    query: str,
    category: str | None = None,
    tag: str | None = None,
    limit: int = 5,
) -> str:
    """Search the team knowledge base and skills; use FIRST for any BRAVO 10R2 question.

    Use before answering or coding anything about BRAVO tables, columns, views, stored
    procedures, triggers, partitions, Layout XML, wizards, vouchers, tax rules or project
    conventions. Accepts Vietnamese with or without accents (e.g. 'quy tac partition').
    Then read full sections with get_chunk or linked docs with get_related. When the result
    contains recommended_skill, load it with get_skill before continuing.

    Args:
        query: Search keywords or technical terms.
        category: Optional filter ('knowledge_base' or 'skills').
        tag: Optional tag filter.
        limit: Maximum number of chunks to return (1-25).
    """
    idx = _get_indexer()
    hits = idx.search_chunks(query=query, category=category, tag=tag, limit=limit)
    recommended = _recommend_skill(idx, query) if category != "skills" else None
    _log_usage(
        "search_knowledge",
        query=query,
        category=category,
        hits=len(hits),
        recommended_skill=recommended["name"] if recommended else None,
    )
    payload: dict[str, Any] = {"query": query, "count": len(hits), "results": hits}
    if not hits:
        payload["hint"] = "No matching chunks found. Try broader keywords or call list_catalog()."
    if recommended:
        payload["recommended_skill"] = recommended
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def get_chunk(chunk_id: str, context: int = 0) -> str:
    """Read one knowledge section in full, by a chunk_id returned from search_knowledge.

    Use after search_knowledge to read the exact section instead of the whole document.

    Args:
        chunk_id: Exact chunk_id (e.g. 'knowledge_base/standards/partition_rules.md#quy-tac-viet-sql').
        context: Number of neighboring sections before and after to include (0 to 3).
    """
    _log_usage("get_chunk", chunk_id=chunk_id)
    chunk = _get_indexer().get_chunk(chunk_id=chunk_id, context=context)
    if chunk is None:
        return json.dumps(
            {
                "error": f"Chunk '{chunk_id}' not found.",
                "hint": "Call search_knowledge() first to obtain a valid chunk_id.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return json.dumps(chunk, ensure_ascii=False, indent=2)


@mcp.tool()
def search_code_examples(query: str, lang: str | None = None, limit: int = 5) -> str:
    """Find verified SQL, XML, PowerShell or Python snippets from the team knowledge base.

    Use before writing BRAVO SQL/PLpgSQL, Layout XML tags, evaluators or CLI commands, to copy
    the team's proven pattern instead of inventing one. When the result contains
    recommended_skill, load it with get_skill before continuing.

    Args:
        query: Technical identifiers or keywords (e.g. 'CREATE TEMP TABLE', 'my.context_info').
        lang: Optional language filter ('sql', 'xml', 'powershell', 'python').
        limit: Maximum number of code snippets to return (1-20).
    """
    idx = _get_indexer()
    samples = idx.search_code_examples(query=query, lang=lang, limit=limit)
    recommended = _recommend_skill(idx, query)
    _log_usage(
        "search_code_examples",
        query=query,
        lang=lang,
        hits=len(samples),
        recommended_skill=recommended["name"] if recommended else None,
    )
    payload: dict[str, Any] = {"query": query, "lang": lang, "count": len(samples), "samples": samples}
    if not samples:
        payload["hint"] = "No matching code blocks found. Try removing the lang filter or broadening query."
    if recommended:
        payload["recommended_skill"] = recommended
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def get_related(doc_id: str, max_depth: int = 2) -> str:
    """List documents linked to a knowledge doc or skill ([[wikilinks]], depends_on, related_to).

    Use when one document is not enough: to find prerequisite conventions, gotchas or
    neighbouring modules before changing related tables, layouts or procedures.

    Args:
        doc_id: Full doc_id or unique filename stem (e.g. 'sql_reviewer').
        max_depth: Maximum traversal depth (1 to 4).
    """
    _log_usage("get_related", doc_id=doc_id)
    idx = _get_indexer()
    resolved = idx.resolve_doc_id(doc_id)
    if resolved is None:
        return json.dumps(
            {
                "error": f"Document '{doc_id}' not found.",
                "hint": "Call list_catalog() to check valid doc_id values.",
            },
            ensure_ascii=False,
            indent=2,
        )
    neighbors = idx.get_graph_neighbors(doc_id=resolved, max_depth=max_depth)
    return json.dumps(
        {"source_doc": resolved, "count": len(neighbors), "related": neighbors},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def read_document(doc_id: str) -> str:
    """Read the complete raw Markdown of a knowledge document or skill.

    Use when the whole file is needed (e.g. a full convention or a skill checklist).
    For a single section prefer search_knowledge + get_chunk; to pick a skill use get_skill.

    Args:
        doc_id: Full doc_id or unique filename stem (e.g. 'partition_rules').
    """
    _log_usage("read_document", doc_id=doc_id)
    content = _get_indexer().read_document(doc_id=doc_id)
    if content is None:
        return json.dumps(
            {
                "error": f"Document '{doc_id}' not found.",
                "hint": "Call list_catalog() to list available documents.",
            },
            ensure_ascii=False,
            indent=2,
        )
    return content


# ---------------------------------------------------------------------------
# Layout tools: deterministic helpers that replace hand-written scripts in skills.
# They take and return text only (no DB access, no file writes), so they work the
# same on stdio and on the shared LAN server.
# ---------------------------------------------------------------------------


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def layout_decode(layoutdata: str, pretty: bool = True) -> str:
    """Turn a dbo.b00layoutdata value into readable XML (unzip + tab-indented, LF, no BOM).

    Use this instead of writing Python to unzip a layout. Get the value with
    `SELECT encode(layoutdata, 'base64') FROM dbo.b00layoutdata WHERE id = ...` (or pass \\x hex).
    Returns JSON: xml, zip_entry, zip_bytes, zip_md5 (compare with md5(layoutdata) on the DB), warnings.
    Save the xml as *_Original.xml before editing.

    Args:
        layoutdata: base64 text (line breaks allowed) or \\x hex of the bytea.
        pretty: False returns the stored XML unchanged except BOM/line endings.
    """
    _log_usage("layout_decode", size=len(layoutdata))
    try:
        return _json(layout_tools.decode_layout(layoutdata, pretty=pretty))
    except (ValueError, zipfile.BadZipFile, UnicodeDecodeError) as exc:
        return _json({"error": str(exc)})


@mcp.tool()
def layout_encode(xml: str) -> str:
    """Pack layout XML the way BRAVO stores it: minified, UTF-8 without BOM, ZIP entry 'Xml', base64.

    Use when a layout must go into the DB by script. For NEW layouts prefer gen_registration_sql,
    which wraps this in UP/REVERT scripts. Edits to EXISTING layouts are delivered as
    *_Original.xml + *_New.xml, not as an UPDATE script, unless the user asks for one.
    Returns JSON: base64, zip_bytes, zip_md5, xml_bytes (round trip already verified).

    Args:
        xml: Full layout XML text (pretty or minified).
    """
    _log_usage("layout_encode", size=len(xml))
    try:
        return _json(layout_tools.encode_layout(xml))
    except ValueError as exc:
        return _json({"error": str(exc)})


@mcp.tool()
def layout_lint(xml: str, datasource_xml: str | None = None) -> str:
    """Check a BRAVO layout XML before delivery; use after every layout edit.

    Errors (must fix): not well-formed, duplicate sibling node names.
    Warnings: missing any of the 5 languages in Text/Caption, two comments in a row (Layout
    Designer drops the 2nd), &quot; in text values, \\r\\r\\n line endings, BOM, and - when
    datasource_xml is given - <Execute> calling an evaluator not defined in the <DataSource>.
    A <DataSource> also gets a summary of Validators and AllowNulls=False columns.

    Args:
        xml: Layout XML to check (<DataSource>, Layout1, SubLayout, MainWindow...).
        datasource_xml: Optional <DataSource> XML of the same form, to check <Execute> references.
    """
    _log_usage("layout_lint", size=len(xml), with_datasource=bool(datasource_xml))
    return _json(layout_tools.lint_layout(xml, datasource_xml))


@mcp.tool()
def gen_registration_sql(
    command_key: str,
    screen_type: str | None = None,
    texts: dict[str, str] | None = None,
    user_id: int | None = None,
    layouts: list[dict[str, Any]] | None = None,
    ctorargs: str | None = None,
    module_id: int | None = None,
    parent_id: int = 1592,
    custom_flags: int = 32768,
    category_flags: int = 1,
    register_command: bool = True,
    author: str | None = None,
) -> str:
    """Generate idempotent UP + REVERT SQL that registers a NEW BRAVO function and its NEW layouts.

    Use instead of hand-writing INSERTs into dbo.b00command / b00module1 / b00layout / b00layoutdata.
    Every layout is linted (errors stop generation) and packed like layout_encode. Scripts include
    SET LOCAL search_path = dbo, public, WHERE NOT EXISTS guards, size/md5 checks, and a REVERT that
    deletes only what was added. Not for editing existing layouts (deliver *_Original/*_New.xml).
    Returns JSON: files {name: sql}, run_order, layouts (sizes, md5), warnings, notes.
    The caller saves the files and adds the package's running number to their names.

    Args:
        command_key: New command key / formname, e.g. 'REP05_MyReport', 'EDIT_MyCat'.
        screen_type: explorer | editor | report | uspcaller | wizard | dashboard (sets dllname/classname).
        texts: Names in 6 languages: {vi, en, fr, ja, zh, ko} - all required.
        user_id: b00user id for createdby/modifiedby of layouts (required when layouts are given).
        layouts: [{layoutname: '<DataSource>'|'Layout1'|<sublayout>, xml: str, istemplate?: int}];
            istemplate defaults to 3 for <DataSource>, 0 for Layout1, 4 otherwise.
        ctorargs: Required for explorer/editor (e.g. 'TemplateName=CatEditor;'); report '' and
            uspcaller 'Mode=UspCaller;' by default.
        module_id: Optional dbo.b00module1 moduleid (e.g. 4 = Accounting); omitted = no b00module1 row.
        parent_id: Command group (1592 FUNC_OTHER, 1546 FUNC_ASSET, 1547 FUNC_IVN, 129 FUNC_SYSTEM).
        custom_flags: b00command.customflags (verified sample: 32768).
        category_flags: b00command.categoryflags (verified sample: 1 = Accounting).
        register_command: False = only the layout scripts (command already exists).
        author: Optional name for the header comment.
    """
    _log_usage(
        "gen_registration_sql",
        command_key=command_key,
        screen_type=screen_type,
        layouts=[str(item.get("layoutname", "")) for item in (layouts or []) if isinstance(item, dict)],
    )
    try:
        result = layout_tools.build_registration_sql(
            command_key=command_key,
            screen_type=screen_type,
            texts=texts,
            parent_id=parent_id,
            ctorargs=ctorargs,
            module_id=module_id,
            custom_flags=custom_flags,
            category_flags=category_flags,
            layouts=layouts,
            user_id=user_id,
            register_command=register_command,
            author=author,
        )
    except (ValueError, KeyError, TypeError) as exc:
        return _json({"error": str(exc)})
    return _json(result)


@mcp.tool()
def find_layout_examples(
    query: str = "",
    kind: str | None = None,
    command_filter: str = "",
    regex: bool = False,
    limit: int = 5,
    context: int = 300,
) -> str:
    """Find real BRAVO layouts that use a tag, value or pattern, with counts and short snippets.

    Use before writing new layout XML, to copy a proven pattern instead of guessing (e.g.
    'BravoExpandingPanel', '<DefinitionTableName>', 'OpenVoucherCommand'). Searches the export
    of ~2,700 live layouts (layouts_xml/), not the DB: confirm details on the DB when it matters.
    Coverage: <DataSource> of every screen type; Layout1 only for Explorer, Editor and Reporter
    (incl. USPCaller); MainWindow menus. Wizard/Dashboard Layout1 and SubLayouts are not exported,
    so 0 hits there does not mean the pattern is unused.

    Args:
        query: Text to find (case-insensitive); a regex when regex=True. Empty = list forms
            matching command_filter.
        kind: datasource | form | report | explorer | mainwindow (default: all).
        command_filter: Keep only forms whose b00command key/dllname/ctorargs contains this,
            e.g. 'Mode=UspCaller', 'Wizard', 'DefinitionCommandKey'.
        regex: Treat query as a regular expression.
        limit: Number of example files to return (1-20).
        context: Characters of context around each match (50-2000).
    """
    _log_usage("find_layout_examples", query=query, kind=kind, command_filter=command_filter)
    base = layout_tools.resolve_layouts_dir([get_default_syncer().active_dir])
    if base is None:
        return _json(
            {
                "error": "layouts_xml/ export not found on this server.",
                "hint": "Set LAYOUTS_XML_DIR or place the export in <data dir>/layouts_xml.",
            }
        )
    try:
        return _json(
            layout_tools.find_examples(
                base, query=query, kind=kind, command_filter=command_filter,
                regex=regex, limit=limit, context=context,
            )
        )
    except (ValueError, re.error) as exc:
        return _json({"error": str(exc)})


# ---------------------------------------------------------------------------
# Prompts and resources: let users invoke a skill explicitly
# (/mcp__team-brain-mcp__apply_skill in Claude Code, or @-mention skill://<name>).
# ---------------------------------------------------------------------------


@mcp.prompt(
    name="apply_skill",
    description="Load the team skill that best fits a task and work under its instructions.",
)
def apply_skill_prompt(task: str) -> str:
    skill_text = get_skill(task)
    return (
        "Apply the team skill below to this task. Follow its steps and checklists, "
        "and use the TeamBrain tools it references.\n\n"
        f"Task: {task}\n\n{skill_text}"
    )


@mcp.resource(
    "skill://{name}",
    name="skill",
    description="Full Markdown of a team skill by name, e.g. skill://bravo-wizard-builder.",
    mime_type="text/markdown",
)
def skill_resource(name: str) -> str:
    idx = _get_indexer()
    resolved = idx.resolve_doc_id(name)
    if resolved is None or not resolved.startswith("skills/"):
        raise ValueError(f"Skill '{name}' not found. Read teambrain://skills for valid names.")
    _log_usage("resource:skill", doc_id=resolved)
    return idx.read_document(resolved) or ""


@mcp.resource(
    "teambrain://skills",
    name="skills-catalog",
    description="All team skills with name, title and when_to_use.",
    mime_type="application/json",
)
def skills_catalog_resource() -> str:
    items = [
        {"name": i["name"], "title": i["title"], "when_to_use": i.get("when_to_use", "")}
        for i in _get_indexer().list_catalog(category="skills")
    ]
    return json.dumps(items, ensure_ascii=False, indent=2)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run team-brain-mcp server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="MCP transport protocol (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("MCP_HOST", "127.0.0.1"),
        help="Bind host for streamable-http transport (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MCP_PORT", "8765")),
        help="Bind port for streamable-http transport (default: 8765).",
    )
    parser.add_argument(
        "--data-dir",
        default="",
        help="Override KB_DATA_DIR path containing knowledge_base/ and skills/.",
    )
    parser.add_argument(
        "--db-path",
        default="",
        help="Override KB_DB_PATH SQLite file location (default: <data_dir>/.cache/team_brain.db).",
    )
    parser.add_argument(
        "--sync-interval",
        type=float,
        default=float(os.environ.get("KB_SYNC_INTERVAL", "15")),
        help="Background sync interval in seconds (0 disables background thread; default: 15).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for team-brain-mcp."""
    args = _parse_args(argv)
    if args.data_dir:
        os.environ["KB_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())
        reset_default_syncer()
    if args.db_path:
        os.environ["KB_DB_PATH"] = args.db_path

    _ensure_fresh_index(force=True)
    stop_bg = _start_background_sync(args.sync_interval)

    try:
        if args.transport == "streamable-http":
            http_kwargs: dict[str, Any] = {
                "transport": "streamable-http",
                "host": args.host,
                "port": args.port,
                "stateless_http": True,
            }
            if TransportSecuritySettings is not None:
                # Allow direct LAN IP and localhost connections without DNS-rebinding 400 errors.
                http_kwargs["transport_security"] = TransportSecuritySettings(
                    enable_dns_rebinding_protection=False
                )
            mcp.run(**http_kwargs)
        else:
            mcp.run(transport="stdio")
    finally:
        if stop_bg is not None:
            stop_bg.set()
        if _indexer is not None:
            _indexer.close()


if __name__ == "__main__":
    main()
