"""Tests for the zero-dependency usage analytics dashboard (/stats, /stats.json, CLI stats)."""

from __future__ import annotations

import json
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
    assert stats["hot_docs"][0]["doc_id"] == "knowledge_base/tax.md"
    assert stats["hot_docs"][0]["count"] == 3
    assert stats["hot_skills"][0]["name"] == "sql-reviewer"
    assert stats["zero_hit_queries"][0]["count"] == 1
    assert stats["stale_docs"][0]["doc_id"] == "knowledge_base/tax.md"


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
