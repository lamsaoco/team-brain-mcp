"""Unit and integration tests for team-brain-mcp indexer and syncer."""

from __future__ import annotations

import os
import time
from pathlib import Path

from team_brain_mcp.indexer import Indexer, normalize_vi
from team_brain_mcp.sync import DataSyncer, compute_dir_hash


def _create_sample_tree(root: Path) -> None:
    kb = root / "knowledge_base"
    sk = root / "skills"
    kb.mkdir(parents=True, exist_ok=True)
    sk.mkdir(parents=True, exist_ok=True)

    (kb / "db_conventions.md").write_text(
        """---
title: "Quy chuẩn CSDL Nội bộ"
summary: "Quy tắc đặt tên bảng và phân vùng dữ liệu."
tags: [postgresql, partition, standards]
related_to: [query_optimization]
---

# Quy chuẩn CSDL

## Quy tắc Partition 2 cấp
Luôn lọc `branchcode` và khoảng `docdate` để kích hoạt Partition Pruning.
Xem thêm [[query_optimization]].

```sql
SELECT *
FROM dbo.orders_fact
WHERE branchcode = 'A01'
  AND docdate BETWEEN '2026-01-01' AND '2026-01-31';
```

## Vượt khóa sổ
Khi chạy dữ liệu test phải dùng `SET LOCAL my.context_info = 'x55555'`.
""",
        encoding="utf-8",
    )

    (kb / "query_optimization.md").write_text(
        """---
title: "Tối ưu Truy vấn"
summary: "Hướng dẫn tối ưu hiệu năng truy vấn trên bảng lớn."
tags: [performance, sql]
---

# Tối ưu Truy vấn

## Chỉ mục và Tìm kiếm
Liên kết ngược về [[db_conventions]] để kiểm tra chu trình.
""",
        encoding="utf-8",
    )

    (sk / "sql_reviewer.md").write_text(
        """---
title: "Skill Review Code SQL"
summary: "Checklist kiểm tra code SQL trước khi bàn giao."
tags: [skill, sql]
depends_on: [db_conventions, query_optimization]
---

# SQL Reviewer

## Checklist
1. Kiểm tra [[db_conventions|quy chuẩn CSDL]] và [[query_optimization]].
2. Luôn chạy `pg_get_functiondef` trước khi sửa.
""",
        encoding="utf-8",
    )


def test_normalize_vi() -> None:
    assert normalize_vi("Quy tắc vượt khóa sổ ĐẶC BIỆT") == "quy tac vuot khoa so dac biet"


def test_chunk_splitting_and_context_neighbors(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    idx = Indexer()
    idx.rebuild(tmp_path)

    catalog = idx.list_catalog()
    assert len(catalog) == 3

    # Accent-insensitive Vietnamese search
    hits = idx.search_chunks("quy tac partition")
    assert hits
    top = hits[0]
    assert top["doc_id"] == "knowledge_base/db_conventions.md"
    assert "#" in top["chunk_id"]

    # Fetch chunk with neighboring context=1
    chunk_only = idx.get_chunk(top["chunk_id"], context=0)
    chunk_with_ctx = idx.get_chunk(top["chunk_id"], context=1)
    assert chunk_only is not None
    assert chunk_with_ctx is not None
    assert len(chunk_with_ctx["content"]) > len(chunk_only["content"])
    assert "Vượt khóa sổ" in chunk_with_ctx["content"]


def test_fts5_special_character_escaping(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    idx = Indexer()
    idx.rebuild(tmp_path)

    for tricky in ("my.context_info", "dbo.b30*", "<DataSource>", "x55555-test"):
        # Must never raise sqlite3.OperationalError
        res = idx.search_chunks(tricky)
        assert isinstance(res, list)

    context_hits = idx.search_chunks("my.context_info")
    assert context_hits
    assert context_hits[0]["doc_id"] == "knowledge_base/db_conventions.md"


def test_code_examples_search(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    idx = Indexer()
    idx.rebuild(tmp_path)

    sql_hits = idx.search_code_examples("orders_fact branchcode", lang="sql")
    assert sql_hits
    assert sql_hits[0]["language"] == "sql"
    assert "orders_fact" in sql_hits[0]["code"]

    # Non-matching language filter should return empty
    assert idx.search_code_examples("orders_fact", lang="xml") == []


def test_graph_traversal_and_cycle_prevention(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    idx = Indexer()
    idx.rebuild(tmp_path)

    neighbors = idx.get_graph_neighbors("skills/sql_reviewer.md", max_depth=2)
    related_ids = {n["related_doc"] for n in neighbors}
    assert "knowledge_base/db_conventions.md" in related_ids
    assert "knowledge_base/query_optimization.md" in related_ids

    # Cycle A -> B -> A must terminate cleanly and never include start node
    cycle_neighbors = idx.get_graph_neighbors("knowledge_base/db_conventions.md", max_depth=3)
    cycle_ids = [n["related_doc"] for n in cycle_neighbors]
    assert "knowledge_base/db_conventions.md" not in cycle_ids
    assert "knowledge_base/query_optimization.md" in cycle_ids


def test_related_docs_ranks_explicit_links_first(tmp_path: Path) -> None:
    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    head = "---\ntitle: {0}\nsummary: s\n{1}---\n# {0}\n"
    (kb / "a.md").write_text(head.format("A", "depends_on: [z]\nrelated_to: [y]\n") + "See [[b]] and [[missing]].\n", encoding="utf-8")
    (kb / "b.md").write_text(head.format("B", "") + "See [[far]].\n", encoding="utf-8")
    (kb / "c.md").write_text(head.format("C", "depends_on: [a]\n"), encoding="utf-8")
    for name in ("y", "z", "far"):
        (kb / f"{name}.md").write_text(head.format(name, ""), encoding="utf-8")
    idx = Indexer()
    idx.rebuild(tmp_path)
    assert [Path(n["doc_id"]).stem for n in idx.related_docs("a")] == ["z", "y", "b", "c"]
    deep = idx.related_docs("a", max_depth=3)
    assert Path(deep[-1]["doc_id"]).stem == "far" and deep[-1]["hops"] == 2


def test_read_document_by_id_or_stem(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    idx = Indexer()
    idx.rebuild(tmp_path)

    assert idx.read_document("knowledge_base/db_conventions.md") is not None
    assert idx.read_document("db_conventions") is not None
    assert idx.read_document("non_existent_doc.md") is None


def test_data_syncer_detects_local_changes_and_cooldown(tmp_path: Path) -> None:
    _create_sample_tree(tmp_path)
    syncer = DataSyncer(data_dir=tmp_path, repo_url="", cooldown_seconds=60.0)

    active_dir, changed_first = syncer.sync(force=True)
    assert active_dir == tmp_path.resolve()
    assert changed_first is True

    # Within cooldown -> returns False without rescanning
    _, changed_cooldown = syncer.sync(force=False)
    assert changed_cooldown is False

    # Modify file and force sync -> returns True
    target = tmp_path / "knowledge_base" / "db_conventions.md"
    old_hash = compute_dir_hash(tmp_path)
    target.write_text(target.read_text(encoding="utf-8") + "\nNew line\n", encoding="utf-8")
    # Ensure mtime_ns changes even on coarse filesystems
    future_ns = time.time_ns() + 1_000_000_000
    os.utime(target, ns=(future_ns, future_ns))
    new_hash = compute_dir_hash(tmp_path)
    assert new_hash != old_hash

    _, changed_forced = syncer.sync(force=True)
    assert changed_forced is True


def test_persistent_sqlite_db_skips_rebuild_when_unchanged(tmp_path: Path) -> None:
    """Verify persistent WAL SQLite file skips rebuild on reopen unless Markdown files change."""
    _create_sample_tree(tmp_path)
    db_file = tmp_path / ".cache" / "team_brain.db"
    h1 = compute_dir_hash(tmp_path)

    idx1 = Indexer(db_path=db_file)
    assert idx1.needs_rebuild(h1) is True
    idx1.rebuild(tmp_path, dir_hash=h1)
    assert idx1.needs_rebuild(h1) is False
    idx1.close()

    assert db_file.is_file()

    # Reopen existing DB without calling rebuild() -> must load stem map and search directly.
    idx2 = Indexer(db_path=db_file)
    try:
        assert idx2.needs_rebuild(h1) is False
        assert idx2.resolve_doc_id("db_conventions") == "knowledge_base/db_conventions.md"
        hits = idx2.search_chunks("quy tac partition")
        assert hits
        assert hits[0]["doc_id"] == "knowledge_base/db_conventions.md"

        # Modify a Markdown file -> hash changes -> needs_rebuild becomes True.
        target = tmp_path / "knowledge_base" / "db_conventions.md"
        target.write_text(
            target.read_text(encoding="utf-8") + "\n## Muc moi\nNoi dung dong bo tu dong.\n",
            encoding="utf-8",
        )
        future_ns = time.time_ns() + 1_000_000_000
        os.utime(target, ns=(future_ns, future_ns))
        h2 = compute_dir_hash(tmp_path)
        assert h2 != h1
        assert idx2.needs_rebuild(h2) is True
        idx2.rebuild(tmp_path, dir_hash=h2)
        assert idx2.needs_rebuild(h2) is False
        assert idx2.search_chunks("dong bo tu dong")
    finally:
        idx2.close()


def test_utf8_bom_frontmatter_parsing(tmp_path: Path) -> None:
    """Verify PowerShell UTF-8 BOM files preserve YAML frontmatter and tags."""
    kb = tmp_path / "knowledge_base"
    kb.mkdir(parents=True)
    (kb / "bom_doc.md").write_bytes(
        (
            "\ufeff---\n"
            'title: "BOM Title"\n'
            'summary: "BOM Summary"\n'
            "tags: [sql, bom]\n"
            "---\n\n## Section 1\nBody text\n"
        ).encode("utf-8")
    )

    idx = Indexer()
    idx.rebuild(tmp_path)
    catalog = idx.list_catalog()
    assert len(catalog) == 1
    assert catalog[0]["title"] == "BOM Title"
    assert catalog[0]["summary"] == "BOM Summary"
    assert "bom" in catalog[0]["tags"]


def test_resolve_db_path_falls_back_on_unc_path() -> None:
    """Verify UNC/SMB network paths automatically place team_brain.db in local cache."""
    from team_brain_mcp.server import _resolve_db_path

    unc_dir = Path(r"\\fileserver\TeamShare\team-brain-data")
    resolved = _resolve_db_path(unc_dir)
    assert isinstance(resolved, Path)
    assert ".cache" in resolved.parts
    assert resolved.name == "team_brain.db"
    assert not str(resolved).startswith("\\\\")


def test_frontmatter_keywords_and_aliases_improve_search(tmp_path: Path) -> None:
    """Verify keywords and aliases in YAML frontmatter are indexed for natural-language queries."""
    kb = tmp_path / "knowledge_base"
    kb.mkdir(parents=True)
    (kb / "tuning.md").write_text(
        """---
title: "SQL Partition Guide"
summary: "Best practices for partitioned tables."
tags: [sql, partition]
keywords: [chạy lâu, quét nhiều bảng con]
aliases: [slow query fix]
---

# SQL Partition Guide

## Pruning
Filter directly on the partition key.
""",
        encoding="utf-8",
    )

    idx = Indexer()
    idx.rebuild(tmp_path)
    hits_vi = idx.search_chunks("truy vấn chạy quá lâu do quét nhiều bảng con")
    assert hits_vi
    assert hits_vi[0]["doc_id"] == "knowledge_base/tuning.md"

    hits_en = idx.search_chunks("slow query fix")
    assert hits_en
    assert hits_en[0]["doc_id"] == "knowledge_base/tuning.md"


def test_vietnamese_bigram_phrase_and_word_boundary_ranking(tmp_path: Path) -> None:
    """Short Vietnamese syllables stay word-exact and adjacent bigrams outrank scattered matches."""
    kb = tmp_path / "knowledge_base"
    kb.mkdir(parents=True)
    (kb / "esign_guide.md").write_text(
        """---
title: "Quy trình Ký số và Chứng thư số"
tags: [security, esign]
aliases:
  - luồng ký số chứng thư số
---

## Thiết lập ký số
Quy trình ký số và cấp chứng thư số cá nhân trước khi ký tài liệu.
""",
        encoding="utf-8",
    )
    (kb / "revenue_report.md").write_text(
        """---
title: "Báo cáo doanh thu"
tags: [reports, revenue]
---

## So sánh doanh thu kỳ trước
Báo cáo so sánh theo kỳ và chứng từ nguồn source để kiểm tra chung.
""",
        encoding="utf-8",
    )

    idx = Indexer()
    idx.rebuild(tmp_path)
    hits = idx.search_chunks("luong ky so chung thu so", limit=3)
    assert hits
    assert hits[0]["doc_id"] == "knowledge_base/esign_guide.md"


def test_duplicate_heading_diversity_and_compact_tags(tmp_path: Path) -> None:
    """Shared headings do not crowd out distinct hits and returned tags stay compact."""
    kb = tmp_path / "knowledge_base"
    kb.mkdir(parents=True)
    for mod_name in ("mod_a", "mod_b", "mod_c"):
        (kb / f"{mod_name}.md").write_text(
            f"""---
title: "Module {mod_name}"
tags: [{mod_name}, catalog]
keywords: [extra_kw_1, extra_kw_2]
aliases: [extra_alias_1]
---

## Shared Catalog
Màn hình danh mục vật tư dùng chung cho nhiều phân hệ.
""",
            encoding="utf-8",
        )
    (kb / "special_flow.md").write_text(
        """---
title: "Special Workflow"
tags: [workflow]
keywords: [special_search_token]
aliases: [quy trình đặc thù]
---

## Special Workflow
Luồng xử lý danh mục vật tư riêng cho kiểm kê chuyên sâu.
""",
        encoding="utf-8",
    )

    idx = Indexer()
    idx.rebuild(tmp_path)
    hits = idx.search_chunks("danh mục vật tư", limit=2)
    headings = [h["heading"] for h in hits]
    assert "Special Workflow" in headings
    assert headings.count("Shared Catalog") == 1
    for h in hits:
        assert "extra_kw_" not in h["tags"]
        assert "extra_alias_" not in h["tags"]
    kw_hits = idx.search_chunks("special_search_token", limit=2)
    assert kw_hits
    assert kw_hits[0]["doc_id"] == "knowledge_base/special_flow.md"


def test_wal_is_truncated_after_rebuild_and_survives_a_busy_reader(tmp_path: Path) -> None:
    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    (kb / "big.md").write_text("# Big\n\n" + "\n\n".join(f"## S{i}\n{'lorem ipsum ' * 60}" for i in range(300)), encoding="utf-8")
    db_file = tmp_path / "wal.db"
    wal = Path(f"{db_file}-wal")
    idx = Indexer(db_path=db_file)
    other = Indexer(db_path=db_file)
    try:
        idx.rebuild(tmp_path, dir_hash="a")
        assert wal.stat().st_size == 0

        # A reader holding a snapshot blocks truncation; rebuild must still succeed.
        other.conn.execute("BEGIN")
        other.conn.execute("SELECT COUNT(*) FROM chunks").fetchone()
        idx.rebuild(tmp_path, dir_hash="b")
        assert wal.stat().st_size > 0
        assert idx.compact_wal() is False
        other.conn.execute("COMMIT")

        assert idx.compact_wal() is True
        assert wal.stat().st_size == 0
        assert other.search_chunks("lorem")
    finally:
        other.close()
        idx.close()


def test_search_weight_ranks_listings_after_explanations(tmp_path: Path) -> None:
    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    body = "## Stock transfer rules\nStock transfer rules between warehouses.\n"
    listing = "".join(f"### Stock transfer {i}\nStock transfer rules listing row {i}.\n" for i in range(60))
    (kb / "guide.md").write_text(f"---\ntitle: Guide\n---\n{body}", encoding="utf-8")
    (kb / "listing.md").write_text(
        f"---\ntitle: Stock transfer rules\nsearch_weight: 0.3\ntags: [listing]\n---\n{listing}", encoding="utf-8"
    )
    (kb / "broken.md").write_text("---\ntitle: Broken\nsearch_weight: abc\n---\nzebra crossing\n", encoding="utf-8")
    indexer = Indexer(":memory:")
    indexer.rebuild(tmp_path)

    hits = indexer.search_chunks("stock transfer rules", limit=5)
    assert hits[0]["doc_id"] == "knowledge_base/guide.md"
    # Low-weight chunks still show up, both in a plain search and when filtered by tag.
    assert any(h["doc_id"].endswith("listing.md") for h in hits)
    assert indexer.search_chunks("stock transfer rules", tag="listing", limit=3)
    # An invalid value falls back to the normal weight.
    assert indexer.search_chunks("zebra crossing")[0]["doc_id"].endswith("broken.md")


def test_table_columns_for_exact_table_names(tmp_path: Path) -> None:
    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    (kb / "tables.md").write_text(
        "---\ntitle: Tables\nsearch_weight: 0.5\n---\n"
        "### b20item — Items\n- Màn hình: `EDIT_Item`\n- Cột: id, code, name\n- Liên kết: none\n\n"
        "### b20iteminfo\n- Cột: id, itemid\n\n### b20dept — Departments\n- Cột: id, deptcode\n\n"
        "### b20empty — No column line\nText only.\n",
        encoding="utf-8",
    )
    (kb / "guide.md").write_text("---\ntitle: Guide\n---\n### b20guide\n- Cột: not a listing\n", encoding="utf-8")
    indexer = Indexer(":memory:")
    indexer.rebuild(tmp_path)

    found = indexer.table_columns("cột bảng dbo.B20Item")
    assert [(t["table"], t["columns"]) for t in found] == [("b20item — Items", "id, code, name")]
    assert indexer.get_chunk(found[0]["chunk_id"])
    # At most two tables, in the order of the query; a partial name is not a match.
    assert [t["columns"] for t in indexer.table_columns("b20dept b20iteminfo b20item")] == ["id, deptcode", "id, itemid"]
    for query in ("b20ite", "b20empty", "b20guide", "items name code", ""):
        assert indexer.table_columns(query) == []


def test_simultaneous_searches_while_rebuilding(tmp_path: Path) -> None:
    """Regression: a connection shared by the HTTP worker threads raised sqlite3.InterfaceError."""
    from concurrent.futures import ThreadPoolExecutor

    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    for i in range(30):
        kb.joinpath(f"doc_{i}.md").write_text(
            f"---\ntitle: Doc {i}\n---\n# Doc {i}\n## Ledger\nstock ledger costing {i}\n", encoding="utf-8"
        )
    idx = Indexer(db_path=tmp_path / "kb.db")
    idx.rebuild(tmp_path)

    def search(i: int) -> int:
        return len(idx.search_chunks("stock ledger costing", limit=1 + i % 5))

    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(search, i) for i in range(400)]
        for _ in range(3):
            idx.rebuild(tmp_path)
        assert all(f.result() > 0 for f in futures)
    idx.close()
