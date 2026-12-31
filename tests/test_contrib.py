"""Change requests: proposing, handing over, reviewing, and who may do what."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from team_brain_mcp import contrib, server
from team_brain_mcp.indexer import Indexer
from team_brain_mcp.sync import get_default_syncer, reset_default_syncer

DOC = """---
title: "Quy tắc mẫu"
summary: "Tài liệu mẫu"
---

# Quy tắc mẫu

## 1. Phần đầu

Giá trị cũ là 10.

```sql
-- ## 2. Phần sau (trong code, không phải tiêu đề)
SELECT 1;
```

## 2. Phần sau

Nội dung cuối.
"""


@pytest.fixture()
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "kb"
    doc = root / "knowledge_base/standards/sample_rules.md"
    doc.parent.mkdir(parents=True)
    doc.write_bytes(DOC.encode("utf-8"))
    monkeypatch.setenv("KB_DATA_DIR", str(root))
    monkeypatch.delenv("KB_REPO_URL", raising=False)
    monkeypatch.delenv("KB_CONTRIB_DIR", raising=False)
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    monkeypatch.setenv("KB_USER", "an")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    reset_default_syncer()
    idx = Indexer(db_path=":memory:")
    idx.rebuild(root, dir_hash="t")
    monkeypatch.setattr(server, "_indexer", idx)
    monkeypatch.setattr(server, "_ensure_fresh_index", lambda force=False: None)
    mode(monkeypatch)
    yield root
    idx.close()
    reset_default_syncer()


def mode(monkeypatch: pytest.MonkeyPatch, shared: bool = False, keeper: bool = False) -> None:
    monkeypatch.setattr(server, "_shared_mode", shared)
    monkeypatch.setattr(server, "_keeper_mode", keeper)


def propose(**kw: str) -> dict:
    base = {"title": "Bẫy mới về khóa sổ", "content": "Phải kiểm khóa sổ trước.", "reason": "thiếu", "target_doc": "sample_rules"}
    return json.loads(server.propose_knowledge(**(base | kw)))


def review(action: str, **kw) -> dict:
    return json.loads(server.review_knowledge(action, **kw))


def text(root: Path) -> str:
    return (root / "knowledge_base/standards/sample_rules.md").read_bytes().decode("utf-8")


def test_personal_flow_file_goes_to_keeper_and_is_merged(data: Path, tmp_path: Path, monkeypatch) -> None:
    out = propose(section="1. Phần đầu")
    assert (out["state"], out["kind"]) == ("pending", "add")
    assert text(data) == DOC, "a proposal never changes the KB"
    assert not (data / "_contrib").exists(), "personal requests stay in the user's home"
    propose(title="Sửa số", content="Giá trị mới là 20.", old_text="Giá trị cũ là 10.")

    handed = json.loads(server.my_knowledge_requests())
    assert handed["entries"] == 2 and len(handed["new"]) == 2
    assert json.loads(server.my_knowledge_requests(sent=True))["last_sent"]
    assert json.loads(server.my_knowledge_requests())["new"] == []

    mode(monkeypatch, keeper=True)
    got = review("import", source=handed["file"])
    assert len(got["queued"]) == 2 and not got["unreadable"]
    assert review("import", source=handed["file"])["already_known"] == 2
    shown = review("show", ids=got["queued"])["results"]
    assert all(e["fits"] is True and e["author"].startswith("an@") for e in shown)

    results = review("accept", ids=got["queued"])["results"]
    assert all(Path(r["backup"]).is_file() for r in results)
    merged = text(data)
    assert "Giá trị mới là 20." in merged and "Giá trị cũ" not in merged
    assert merged.index("SELECT 1;") < merged.index("### Bẫy mới về khóa sổ") < merged.index("\n## 2. Phần sau\n")
    assert review("list")["count"] == 0
    assert review("import", source=handed["file"])["already_known"] == 2, "a decided request does not come back"


def test_lan_flow_queues_on_server_and_sender_sees_decision(data: Path, monkeypatch) -> None:
    mode(monkeypatch, shared=True)
    assert "author" in propose()["error"]
    rid = propose(author="Bình")["id"]
    assert (data / "_contrib/pending" / f"{rid}.md").is_file()
    assert propose(author="Chi")["id"] == rid, "the same request is queued once"
    assert "error" in review("accept", ids=[rid]), "nobody can merge through the shared server"
    assert "unreviewed_notes" not in json.loads(server.search_knowledge("bẫy mới khóa sổ"))

    mode(monkeypatch, keeper=True)
    assert "note" in review("reject", ids=[rid])["results"][0]["error"]
    review("reject", ids=[rid], note="đã có ở tài liệu khác")
    mode(monkeypatch, shared=True)
    mine = json.loads(server.my_knowledge_requests(author="bình"))["requests"]
    assert mine[0]["state"] == "rejected" and mine[0]["note"] == "đã có ở tài liệu khác"
    assert json.loads(server.my_knowledge_requests(author="Dũng"))["count"] == 0


def test_new_document_and_crlf(data: Path, monkeypatch) -> None:
    mode(monkeypatch, keeper=True)
    rid = propose(target_doc="knowledge_base/standards/new_doc.md")["id"]
    review("accept", ids=[rid])
    assert (data / "knowledge_base/standards/new_doc.md").read_text(encoding="utf-8").startswith("---\ntitle: Bẫy mới")
    doc = data / "knowledge_base/standards/sample_rules.md"
    doc.write_bytes(DOC.replace("\n", "\r\n").encode("utf-8"))
    rid = propose(content="Dòng 1\nDòng 2")["id"]
    review("accept", ids=[rid])
    assert "\n" not in text(data).replace("\r\n", "")


@pytest.mark.parametrize(
    "bad",
    [
        {"target_doc": "knowledge_base/../../evil.md"},
        {"target_doc": "C:/Windows/evil.md"},
        {"target_doc": "src/x.md"},
        {"target_doc": "knowledge_base/modules/sample_rules2.txt"},
        {"section": "Không có mục này"},
        {"old_text": "không có đoạn này"},
        {"reason": ""},
        {"content": "x" * (contrib.MAX_CONTENT + 1)},
        {"content": "a\n<!-- request:end -->\nb"},
    ],
)
def test_bad_requests_are_refused(data: Path, bad: dict) -> None:
    assert "error" in propose(**bad)
    assert not list((contrib.Path.home() / ".team-brain-mcp").rglob("*.md"))


def test_stale_correction_is_not_merged(data: Path, monkeypatch) -> None:
    mode(monkeypatch, keeper=True)
    rid = propose(content="mới", old_text="Giá trị cũ là 10.")["id"]
    doc = data / "knowledge_base/standards/sample_rules.md"
    doc.write_text(DOC.replace("là 10", "là 11"), encoding="utf-8")
    assert "0 times" in review("accept", ids=[rid])["results"][0]["error"]
    assert review("list")["count"] == 1 and "là 11" in text(data)
    assert "not a request id" in review("reject", ids=["../../x"], note="a")["results"][0]["error"]


def test_secrets_are_masked(data: Path) -> None:
    rid = propose(content="postgresql://u:matkhau1@host/db và password: abc123")["id"]
    saved = server._contrib_store().get(rid)["content"]
    assert "matkhau1" not in saved and "abc123" not in saved


def test_own_notes_and_reminders(data: Path, monkeypatch) -> None:
    store = server._contrib_store()
    entry = {"title": "Bẫy khóa sổ kho", "content": "x", "reason": "y", "kind": "add",
             "target_doc": "knowledge_base/standards/sample_rules.md", "created": "2020-01-01T00:00:00"}
    store.add(entry)
    first = json.loads(server.search_knowledge("bẫy khóa sổ kho"))
    assert first["unreviewed_notes"][0]["title"] == "Bẫy khóa sổ kho" and "chưa gửi" in first["notice"]
    assert "notice" not in json.loads(server.search_knowledge("bẫy khóa sổ kho")), "once a day"
    assert "unreviewed_notes" not in json.loads(server.search_knowledge("tính lương thưởng"))


def test_each_role_gets_only_its_request_tools(monkeypatch) -> None:
    removed: list[str] = []
    monkeypatch.setattr(server.mcp, "remove_tool", removed.append)
    monkeypatch.setattr(server, "_shared_mode", False)
    monkeypatch.setattr(server, "_keeper_mode", False)
    server._configure_roles("stdio", admin=True)
    assert server._keeper_mode and removed == ["propose_knowledge", "my_knowledge_requests"]
    removed.clear()
    server._configure_roles("streamable-http", admin=True)
    assert server._shared_mode and not server._keeper_mode and removed == ["review_knowledge"]
    server._configure_roles("stdio", admin=False)
    assert not server._keeper_mode and len(removed) == 2


def test_git_mirror_refuses_merge(data: Path, monkeypatch) -> None:
    mode(monkeypatch, keeper=True)
    rid = propose()["id"]
    syncer = get_default_syncer()
    monkeypatch.setattr(syncer, "repo_url", "https://example.invalid/x.git")
    monkeypatch.setattr(syncer, "explicit_data_dir", None)
    assert "Git mirror" in review("accept", ids=[rid])["error"]
