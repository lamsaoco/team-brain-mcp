"""Tests for the zero-dependency usage analytics dashboard (/stats, /stats.json, CLI stats)."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from team_brain_mcp import dashboard, server


def _write_sample_logs(tmp_path: Path) -> Path:
    log_dir = tmp_path / ".cache"
    log_dir.mkdir(parents=True, exist_ok=True)
    rotated = log_dir / "usage_log.jsonl.1"
    rotated.write_text(
        json.dumps({"ts": "2026-12-20T09:00:00", "tool": "read_document", "doc_id": "knowledge_base/tax.md"}) + "\n"
        + "not-valid-json\n",
        encoding="utf-8",
    )
    active = log_dir / "usage_log.jsonl"
    rows = [
        {
            "ts": "2026-12-27T10:00:00",
            "tool": "search_knowledge",
            "query": "cach tinh thue",
            "hits": 3,
            "top": ["knowledge_base/tax.md", "knowledge_base/vat.md"],
        },
        {
            "ts": "2026-12-27T10:05:00",
            "tool": "search_knowledge",
            "query": "<script>alert(1)</script> khong thay",
            "hits": 0,
        },
        {
            "ts": "2026-12-28T08:00:00",
            "tool": "get_chunk",
            "chunk_id": "knowledge_base/tax.md#section-1",
        },
        {
            "ts": "2026-12-28T08:02:00",
            "tool": "get_skill",
            "task": "review sql",
            "picked": ["sql-reviewer"],
        },
    ]
    active.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return active


def test_collect_stats_aggregates_logs_and_rotated_file(tmp_path: Path) -> None:
    log_path = _write_sample_logs(tmp_path)
    catalog = [
        {"category": "knowledge_base", "doc_id": "knowledge_base/tax.md", "title": "Thuế", "last_verified": "2026-01-01"},
        {"category": "knowledge_base", "doc_id": "knowledge_base/vat.md", "title": "GTGT", "last_verified": "2026-12-25"},
        {"category": "knowledge_base", "doc_id": "knowledge_base/unused.md", "title": "Chưa đọc"},
        {"category": "skills", "doc_id": "skills/sql-reviewer.md", "title": "SQL Reviewer"},
    ]
    stats = dashboard.collect_stats(tmp_path, log_path, days=30, catalog=catalog, pending_contrib=2)

    assert stats["total_calls"] == 5
    assert stats["search_total"] == 2
    assert stats["zero_hit_count"] == 1
    assert stats["hit_rate_pct"] == 50.0
    assert stats["pending_contrib"] == 2
    assert stats["unread_docs_count"] == 1
    assert len(stats["daily_series"]) == 14
    assert stats["hourly"][6][10] == 2 and sum(map(sum, stats["hourly"])) == 5  # Sunday 27/12, 10h
    assert stats["hot_docs"][0]["doc_id"] == "knowledge_base/tax.md"
    assert stats["hot_docs"][0]["count"] == 3
    assert stats["hot_skills"][0]["name"] == "sql-reviewer"
    assert stats["zero_hit_queries"][0]["count"] == 1
    assert stats["stale_docs"][0]["doc_id"] == "knowledge_base/tax.md"


def test_stats_show_what_is_not_used(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    rows = [
        {"ts": "2026-12-28T08:00:00", "tool": "search_knowledge", "query": "mo ngay", "hits": 2, "top": ["knowledge_base/a/one.md#x"]},
        {"ts": "2026-12-28T08:01:00", "tool": "get_chunk", "chunk_id": "knowledge_base/a/one.md#x"},
        {"ts": "2026-12-28T09:00:00", "tool": "search_knowledge", "query": "bo qua", "hits": 2, "top": ["knowledge_base/a/two.md#x"]},
        {"ts": "2026-12-28T09:30:00", "tool": "get_skill", "task": "viec la", "picked": ["s1", "s2"], "result": "candidates"},
        {"ts": "2026-12-28T09:31:00", "tool": "get_skill", "task": "s1", "picked": ["s1", "s2"], "result": "loaded"},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    docs = tmp_path / "knowledge_base/a"
    docs.mkdir(parents=True)
    (docs / "one.md").write_text("---\ntitle: x\nlast_verified: 2020-01-01\n---\n", encoding="utf-8")
    catalog = [{"category": "knowledge_base", "doc_id": f"knowledge_base/a/{n}.md", "title": n} for n in ("one", "two", "three")]
    catalog += [{"category": "skills", "doc_id": f"skills/{n}.md"} for n in ("s1", "s2")]
    s = dashboard.collect_stats(tmp_path, log, days=0, catalog=catalog, layout_tools=False)

    assert [d["doc_id"] for d in s["unused_docs"]] == ["knowledge_base/a/three.md"]
    assert s["folders"] == [{"name": "a", "used": 2, "total": 3}]
    assert [d["doc_id"] for d in s["shown_not_opened"]] == ["knowledge_base/a/two.md"]
    assert s["not_opened_count"] == 1 and s["not_opened"] == [{"text": "bo qua", "day": "28/12"}]
    assert s["hot_skills"] == [{"name": "s1", "count": 1}] and s["unused_skills"] == ["s2"]  # s2 was only a candidate
    assert (s["skill_asked"], s["skill_clear"], s["skill_named"]) == (1, 0, 1) and s["vague_tasks"][0]["text"] == "viec la"
    assert "read_document" in s["unused_tools"] and "layout_lint" not in s["unused_tools"]
    # The date comes from the file: the search index does not keep it.
    assert s["stale_docs"][0]["doc_id"] == "knowledge_base/a/one.md" and s["undated_docs_count"] == 2
    page = dashboard.render_dashboard_html(s)
    assert "Cần điều chỉnh" in page and "1/2 skill chưa ai dùng" in page
    # Every link of the side menu, the number cards and the findings leads to a section of the page.
    assert set(re.findall(r'href="#(\w+)"', page)) == {key for key, _, _ in dashboard._NAV}
    assert all(f'<div class="part" id="{key}">' in page for key, _, _ in dashboard._NAV)
    assert "Không có câu hỏi trắng tay" in page  # an empty panel shrinks to one line


def test_stats_do_not_look_better_than_they_are(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    rows = [
        {"ts": "2026-12-20T08:00:00", "tool": "search_knowledge", "query": "cu", "hits": 2},  # before results were logged
        {"ts": "2026-12-28T08:00:00", "tool": "search_knowledge", "query": "a", "hits": 2, "top": ["knowledge_base/a/one.md#x"]},
        {"ts": "2026-12-28T08:01:00", "tool": "read_document", "doc_id": "two"},
        {"ts": "2026-12-28T08:02:00", "tool": "read_document", "doc_id": "two.md"},
        {"ts": "2026-12-28T09:00:00", "tool": "get_skill", "task": "debug duyet", "picked": ["s1", "s2"], "result": "loaded"},
        {"ts": "2026-12-28T09:01:00", "tool": "get_skill", "task": "s2", "picked": ["s2"], "result": "loaded"},
        {"ts": "2026-12-28T10:00:00", "tool": "get_skill", "task": "viet ham", "picked": ["s2"], "result": "loaded"},
        {"ts": "2026-12-28T10:30:00", "tool": "get_skill", "task": "s1", "picked": ["s1"], "result": "loaded"},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    catalog = [{"category": "knowledge_base", "doc_id": f"knowledge_base/a/{n}.md", "title": n} for n in ("one", "two", "three")]
    catalog += [{"category": "skills", "doc_id": f"skills/{n}.md"} for n in ("s1", "s2")]
    s = dashboard.collect_stats(tmp_path, log, days=0, catalog=catalog)

    # Opened by file name: still the same document. Shown in results is not the same as opened.
    assert s["hot_docs"][0] == {"doc_id": "knowledge_base/a/two.md", "title": "two", "count": 2}
    assert s["opened_docs_count"] == 1 and s["unread_docs_count"] == 1 and s["shown_since"] == "28/12/2026"
    # Calls by name prove nothing about picking; a skill swapped for another right away was a wrong pick.
    assert (s["skill_asked"], s["skill_clear"], s["skill_named"], s["skill_switched"]) == (2, 1, 2, 1)
    assert [(p["skill"], p["instead"]) for p in s["skill_picks"]] == [("s2", ""), ("s1", "s2")]
    assert {h["name"]: h["count"] for h in s["hot_skills"]} == {"s2": 2, "s1": 1}
    page = dashboard.render_dashboard_html(s)
    assert "đổi sang s2" in page and "Lượt tìm nào cũng có kết quả" not in page and "chỉ được ghi từ 28/12/2026" in page


def test_only_what_still_needs_work_is_listed(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    rows = [
        {"ts": "2026-12-28T09:00:00", "tool": "get_skill", "task": "debug duyet", "picked": ["s1", "s2"], "result": "loaded"},
        {"ts": "2026-12-28T09:01:00", "tool": "get_skill", "task": "s2", "picked": ["s2"], "result": "loaded"},
        {"ts": "2026-12-28T10:00:00", "tool": "get_skill", "task": "sua man hinh", "picked": ["s1", "s2"], "result": "candidates"},
        {"ts": "2026-12-28T11:00:00", "tool": "get_skill", "task": "viec la", "picked": ["s1"], "result": "candidates"},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    catalog = [{"category": "knowledge_base", "doc_id": f"knowledge_base/a/{n}.md", "title": n} for n in ("one", "listing")]
    today = {"debug duyet": "s2", "sua man hinh": "s1"}
    s = dashboard.collect_stats(
        tmp_path, log, days=0, catalog=catalog, route=lambda t: today.get(t, ""), listings={"knowledge_base/a/listing.md"}
    )
    # Judged with the skills of today: a wrong pick and a vague task that were fixed are done, the rest stays.
    assert (s["skill_asked"], s["skill_clear"], s["skill_switched"]) == (3, 2, 0)
    assert [v["text"] for v in s["vague_tasks"]] == ["viec la"]
    assert [(p["skill"], p["was"]) for p in s["skill_picks"]] == [("s1", ""), ("s2", "s1")]
    # A lookup listing is not an unused document.
    assert [d["doc_id"] for d in s["unused_docs"]] == ["knowledge_base/a/one.md"] and s["listings_count"] == 1
    # Tools for rare occasions are listed, but only the others are something to adjust.
    assert {"gen_registration_sql", "list_catalog"} <= set(s["unused_tools"])
    findings = " ".join(what for what, _, _ in dashboard._review(s)[1])
    assert "list_catalog" in findings and "gen_registration_sql" not in findings and "1/1 tài liệu chưa dùng tới" in findings


def test_render_dashboard_html_escapes_xss(tmp_path: Path) -> None:
    log_path = _write_sample_logs(tmp_path)
    stats = dashboard.collect_stats(tmp_path, log_path, days=0)
    offline_html = dashboard.render_dashboard_html(stats, host="")

    assert "<svg" in offline_html
    assert "Team Brain MCP" in offline_html
    assert "Câu hỏi trắng tay" in offline_html
    assert 'id="tb-data"' in offline_html
    assert 'data-days="7"' in offline_html
    assert 'data-days="30"' in offline_html
    assert 'data-days="0"' in offline_html
    assert 'id="btn-json"' in offline_html
    assert 'href="/"' not in offline_html
    assert "<script>alert(1)</script>" not in offline_html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in offline_html

    online_html = dashboard.render_dashboard_html(stats, host="127.0.0.1:8765")
    assert 'href="/"' in online_html


def test_http_stats_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_path = _write_sample_logs(tmp_path)
    monkeypatch.setenv("KB_USAGE_LOG", str(log_path))
    monkeypatch.setattr(server, "_build_stats", lambda days=30: dashboard.collect_stats(tmp_path, log_path, days=days))

    client = TestClient(server.mcp.streamable_http_app())
    r_html = client.get("/stats?days=7")
    assert r_html.status_code == 200
    assert "text/html" in r_html.headers["content-type"]
    assert r_html.headers["cache-control"] == "no-store"
    assert "Xu hướng lượt gọi 14 ngày gần nhất" in r_html.text

    r_json = client.get("/stats.json?days=7")
    assert r_json.status_code == 200
    data = r_json.json()
    assert data["days"] == 7
    assert data["total_calls"] >= 4


def test_cli_stats_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    log_path = _write_sample_logs(tmp_path)
    monkeypatch.setenv("KB_USAGE_LOG", str(log_path))
    server.main(["stats", "--data-dir", str(tmp_path), "--days", "0", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["total_calls"] == 5
    assert out["zero_hit_count"] == 1


def test_page_left_on_disk_follows_the_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_path = _write_sample_logs(tmp_path)
    monkeypatch.setattr(server, "_build_stats", lambda days=30: dashboard.collect_stats(tmp_path, log_path, days=days))

    def start_server() -> None:
        server._refresh_dashboard_file(tmp_path)
        for thread in threading.enumerate():
            if thread.name == "team-brain-dashboard":
                thread.join(20)

    page = dashboard.file_path(tmp_path)
    start_server()
    assert not page.exists()  # nobody has opened the dashboard on this machine
    page.write_text("old page", encoding="utf-8")
    start_server()
    text = page.read_text(encoding="utf-8")
    assert 'data-style="calm"' in text and all(f'value="{look}"' in text for look in dashboard._LOOKS)
    assert sorted(k for _, keys in dashboard._LOOK_GROUPS for k in keys) == sorted(dashboard._LOOKS)
    assert set(dashboard._LOOKS) - {"calm"} == set(dashboard._SCENES) == set(dashboard._CARDS)
    assert set(dashboard.look_art.ART) == set(dashboard.look_art.POSTERS) <= set(dashboard._LOOKS)
    assert [p.name for p in page.parent.glob("*.tmp")] == []
