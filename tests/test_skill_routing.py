"""Tests for skill routing: when_to_use metadata, find_skills, get_skill, hints, prompts and resources."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest

from team_brain_mcp import server
from team_brain_mcp.indexer import Indexer


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _create_tree(root: Path) -> None:
    _write(
        root / "knowledge_base" / "standards" / "partition_rules.md",
        """---
title: "Quy tắc Partition"
summary: "Partition 2 cấp theo branchcode và docdate."
tags: [partition, standards]
---

# Quy tắc Partition

## Lọc partition
Luôn lọc `branchcode` và `docdate`.
""",
    )
    _write(
        root / "skills" / "team" / "sql-reviewer.md",
        """---
title: "Skill: Viết & Review SQL"
summary: "Checklist viết hàm và thủ tục."
when_to_use: "Use whenever writing or reviewing SQL functions ufn_* and procedures usp_* (viết hàm, review SQL)."
tags: [skill, sql]
depends_on: [partition_rules]
---

# SQL Reviewer

## Checklist
1. Đọc [[partition_rules]].
""",
    )
    _write(
        root / "skills" / "team" / "wizard-builder.md",
        """---
title: "Skill: Wizard"
summary: "Kiến trúc Wizard nhiều bước."
when_to_use: "Use when designing or debugging a multi-step Wizard screen with GETJSONDATA and refcursor (thiết kế wizard)."
tags: [skill, wizard]
---

# Wizard Builder

## Các tầng
DataSource, Layout1, SubLayout.
""",
    )


@pytest.fixture()
def idx(tmp_path: Path) -> Indexer:
    _create_tree(tmp_path)
    indexer = Indexer(db_path=":memory:")
    indexer.rebuild(tmp_path, dir_hash="t1")
    yield indexer
    indexer.close()


@pytest.fixture()
def srv(idx: Indexer, monkeypatch: pytest.MonkeyPatch) -> Indexer:
    monkeypatch.setattr(server, "_indexer", idx)
    monkeypatch.setattr(server, "_ensure_fresh_index", lambda force=False: None)
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    return idx


def test_list_catalog_exposes_skill_name_and_when_to_use(idx: Indexer) -> None:
    skills = idx.list_catalog(category="skills")
    names = {s["name"]: s for s in skills}
    assert set(names) == {"sql-reviewer", "wizard-builder"}
    assert names["wizard-builder"]["when_to_use"].startswith("Use when designing")
    kb = idx.list_catalog(category="knowledge_base")
    assert "when_to_use" not in kb[0]


def test_find_skills_by_exact_name_and_by_task(idx: Indexer) -> None:
    by_name = idx.find_skills("dùng skill wizard-builder để sửa", limit=3)
    assert [s["name"] for s in by_name] == ["wizard-builder"]
    assert by_name[0]["match"] == "name"

    by_task = idx.find_skills("viet ham ufn tinh thue", limit=2)
    assert by_task[0]["name"] == "sql-reviewer"
    assert by_task[0]["match"] == "search"

    assert idx.find_skills("   ") == []


def test_get_skill_returns_full_content_and_related_docs(srv: Indexer) -> None:
    out = server.get_skill("Thiết kế wizard GETJSONDATA")
    assert out.startswith("# Skill selected: wizard-builder")
    assert "## Các tầng" in out

    out_sql = server.get_skill("sql-reviewer")
    assert "knowledge_base/standards/partition_rules.md" in out_sql

    none = json.loads(server.get_skill("zzzz qqqq"))
    assert none["selected"] is None
    assert {s["name"] for s in none["skills"]} == {"sql-reviewer", "wizard-builder"}


def test_search_results_carry_recommended_skill(srv: Indexer) -> None:
    res = json.loads(server.search_knowledge("wizard GETJSONDATA refcursor"))
    assert res["recommended_skill"]["name"] == "wizard-builder"

    plain = json.loads(server.search_knowledge("branchcode docdate"))
    assert "recommended_skill" not in plain


def test_prompt_and_resources_registered(srv: Indexer) -> None:
    async def _run() -> None:
        prompts = {p.name for p in await server.mcp.list_prompts()}
        assert "apply_skill" in prompts
        templates = {t.uri_template for t in await server.mcp.list_resource_templates()}
        assert "skill://{name}" in templates

        content = await server.mcp.read_resource("skill://wizard-builder")
        assert "# Wizard Builder" in content[0].content

        catalog = await server.mcp.read_resource("teambrain://skills")
        assert {i["name"] for i in json.loads(catalog[0].content)} == {"sql-reviewer", "wizard-builder"}

        msg = await server.mcp.get_prompt("apply_skill", {"task": "viết hàm ufn"})
        assert "sql-reviewer" in msg.messages[0].content.text

    asyncio.run(_run())


def test_usage_log_written_when_enabled(srv: Indexer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_path = tmp_path / "usage.jsonl"
    monkeypatch.setenv("KB_USAGE_LOG", str(log_path))
    server.get_skill("wizard-builder")
    server.search_knowledge("partition")
    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert [r["tool"] for r in records] == ["get_skill", "search_knowledge"]
    assert records[0]["picked"] == ["wizard-builder"]
    assert len(records[1]["top"]) == min(3, records[1]["hits"])
    assert all("#" in chunk_id for chunk_id in records[1]["top"])


def test_v4_database_is_upgraded_on_open(tmp_path: Path) -> None:
    _create_tree(tmp_path / "data")
    db_file = tmp_path / "old.db"
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE index_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO index_state VALUES ('schema_version', '4'), ('dir_hash', 'h');
        CREATE TABLE metadata (doc_id TEXT PRIMARY KEY, category TEXT NOT NULL, title TEXT NOT NULL,
            summary TEXT NOT NULL, tags TEXT NOT NULL, raw_content TEXT NOT NULL);
        """
    )
    conn.commit()
    conn.close()

    upgraded = Indexer(db_path=db_file)
    try:
        assert upgraded.needs_rebuild("h")
        upgraded.rebuild(tmp_path / "data", dir_hash="h")
        assert not upgraded.needs_rebuild("h")
        assert upgraded.find_skills("thiết kế wizard")[0]["name"] == "wizard-builder"
    finally:
        upgraded.close()


def _match(name: str, score: float, coverage: float, match: str = "search") -> dict:
    return {"name": name, "score": score, "coverage": coverage, "match": match}


def test_clear_skill_match_rules() -> None:
    clear = server._is_clear_skill_match
    assert not clear([])
    assert clear([_match("a", 1000.0, 1.0, "name"), _match("b", 1000.0, 1.0, "name")])
    assert clear([_match("a", 5.0, 0.8), _match("b", 2.0, 0.3)])
    assert clear([_match("a", 30.0, 0.35), _match("b", 10.0, 0.3)])
    assert not clear([_match("a", 5.0, 0.35), _match("b", 2.0, 0.3)])  # weak evidence
    assert not clear([_match("a", 30.0, 0.9), _match("b", 28.0, 0.9)])  # too close


def test_get_skill_returns_candidates_when_unsure(srv: Indexer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_is_clear_skill_match", lambda matches: False)
    out = json.loads(server.get_skill("Thiết kế wizard GETJSONDATA"))
    assert out["selected"] is None
    listed = [c["name"] for c in out["candidates"]]
    assert listed[0] == "wizard-builder"
    assert set(listed) | set(out["other_skills"]) == {"sql-reviewer", "wizard-builder"}


def test_get_chunk_lists_every_document_the_author_linked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"rule_{n}" for n in range(5)]
    for name in names:
        _write(tmp_path / "knowledge_base" / f"{name}.md", f"---\ntitle: {name}\n---\n\n# {name}\n\nNội dung.\n")
    _write(
        tmp_path / "knowledge_base" / "main_doc.md",
        f"---\ntitle: Bài chính\nrelated_to: [{', '.join(names)}]\n---\n\n# Bài chính\n\n## Mục một\nNội dung cần đọc.\n",
    )
    indexer = Indexer(db_path=":memory:")
    indexer.rebuild(tmp_path, dir_hash="links")
    monkeypatch.setattr(server, "_indexer", indexer)
    monkeypatch.setattr(server, "_ensure_fresh_index", lambda force=False: None)
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    try:
        hit = next(h for h in indexer.search_chunks("nội dung cần đọc") if "main_doc" in h["doc_id"])
        shown = json.loads(server.get_chunk(hit["chunk_id"]))["see_also"]
        assert set(shown) == {f"knowledge_base/{name}.md" for name in names}
    finally:
        indexer.close()


def test_search_and_catalog_outputs_are_compact(srv: Indexer) -> None:
    raw = server.search_knowledge("wizard GETJSONDATA")
    assert "\n" not in raw
    hit = json.loads(raw)["results"][0]
    assert set(hit) == {"chunk_id", "heading", "snippet"}
    assert json.loads(server.get_chunk(hit["chunk_id"]))["chunk_id"] == hit["chunk_id"]

    assert "get_chunk" in json.loads(raw)["next"]

    documents = json.loads(server.list_catalog())["documents"]
    for folder, items in documents.items():
        for name in items:
            assert srv.resolve_doc_id(name).startswith(folder)
    detailed = json.loads(server.list_catalog(category="skills", detail=True))["items"]
    assert all(i["when_to_use"] for i in detailed)
