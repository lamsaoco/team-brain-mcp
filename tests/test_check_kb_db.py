"""Tests for scripts/check_kb_db.py (KB vs database schema)."""

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "check_kb_db", Path(__file__).resolve().parent.parent / "scripts" / "check_kb_db.py"
)
check_kb_db = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_kb_db)

SNAPSHOT = {
    "names": ["b30order", "b30orderline", "ufn_order_total"],
    "columns": {"b30order": "id,docdate,amount", "b30orderline": "id,orderid,qty"},
}


def _kb(tmp_path: Path, body: str) -> Path:
    folder = tmp_path / "knowledge_base"
    folder.mkdir()
    (folder / "a.md").write_text(body, encoding="utf-8")
    return tmp_path


def test_reports_missing_names_and_columns_with_lines(tmp_path: Path) -> None:
    root = _kb(
        tmp_path,
        "Uses `ufn_order_total`, `ufn_order_gone` and `ufn_order_*`, `b30order_a01_2026`.\n\n"
        "```sql\n-- note; with semicolon\nSELECT id, docno FROM dbo.b30order WHERE amount > 0;\n"
        "SELECT o.id, l.price AS p FROM b30order o JOIN b30orderline l ON l.orderid = o.id;\n```\n",
    )
    result = check_kb_db.check(root, SNAPSHOT)
    assert result["missing_names"] == ["ufn_order_gone: knowledge_base/a.md:1"]
    assert result["bad_columns"] == ["knowledge_base/a.md:5: docno", "knowledge_base/a.md:6: l.price"]


def test_ignore_file_and_valid_sql(tmp_path: Path) -> None:
    root = _kb(
        tmp_path,
        "Old `ufn_order_gone`.\n```sql\nSELECT docdate, SUM(amount) AS total FROM dbo.b30order\n"
        "WHERE docdate >= '2026-01-01' GROUP BY docdate ORDER BY total DESC LIMIT 5;\n```\n",
    )
    (root / "knowledge_base" / ".check_ignore.txt").write_text("ufn_order_gone  # removed\n", encoding="utf-8")
    assert check_kb_db.check(root, SNAPSHOT) == {"missing_names": [], "bad_columns": []}


def test_snapshot_formats_and_exit_codes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KB_CHECK_DSN", raising=False)
    root = _kb(tmp_path, "Uses `b30order`.\n")
    plain = tmp_path / "plain.json"
    plain.write_text(json.dumps(SNAPSHOT), encoding="utf-8")
    wrapped = tmp_path / "mcp.json"
    wrapped.write_text(
        json.dumps({"result": [{"type": "text", "text": str([{"snapshot": json.dumps(SNAPSHOT)}])}]}), encoding="utf-8"
    )
    for snap in (plain, wrapped):
        assert check_kb_db.main(["--data-dir", str(root), "--snapshot", str(snap)]) == 0
    empty = tmp_path / "empty.json"
    empty.write_text("{}", encoding="utf-8")
    assert check_kb_db.main(["--data-dir", str(root), "--snapshot", str(empty)]) == 2
    with pytest.raises(ValueError):
        check_kb_db.snapshot_sql("dbo'; DROP")


def test_stale_status_sections(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _kb(
        tmp_path,
        "# T\n\n### 1. Hiện trạng (01/01/2020)\n- cũ\n\n## Hiện trạng (32/01/2020)\n\nHiện trạng (01/01/2019) trong câu.\n",
    )
    assert check_kb_db.stale_sections(root, 30, today=date(2020, 1, 31)) == [
        "knowledge_base/a.md:6: Hiện trạng (32/01/2020) - invalid date"
    ]
    assert check_kb_db.stale_sections(root, 30, today=date(2020, 2, 1))[1].endswith("(01/01/2020) - 31 days old")
    assert check_kb_db.main(["--data-dir", str(root), "--stale-only"]) == 1
    assert "Names not in" not in capsys.readouterr().out


def test_old_verified(tmp_path: Path) -> None:
    root = _kb(tmp_path, "---\nsource: manual\nlast_verified: 2020-01-01\n---\n# T\n")
    kb = root / "knowledge_base"
    (kb / "b.md").write_text("---\ntitle: b\n---\nlast_verified: 2019-01-01\n", encoding="utf-8")
    (kb / "c.md").write_text('---\nlast_verified: "31/12/2019"\n---\n', encoding="utf-8")
    invalid = "knowledge_base/c.md: last_verified 31/12/2019 - invalid date"
    assert check_kb_db.old_verified(root, 90, today=date(2020, 3, 31)) == ([invalid], 1)
    old, _ = check_kb_db.old_verified(root, 90, today=date(2020, 4, 1))
    assert old == [invalid, "knowledge_base/a.md: last_verified 2020-01-01 - 91 days old"]
