"""The knowledge base as one zip file: packing by the keeper, installing and updating by a colleague."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from team_brain_mcp import package, server
from team_brain_mcp.sync import reset_default_syncer

FILES = {
    "knowledge_base/standards/rules.md": "# Quy tắc\n\n## A\n\nGiá trị cũ là 10.\n",
    "knowledge_base/standards/old.md": "# Cũ\n\n## A\n\nx\n",
    "skills/demo/demo_skill.md": "---\nwhen_to_use: thử\n---\n# Skill thử\n\n## Bước\n\nlàm\n",
    "INSTRUCTIONS.md": "luật",
}
PRIVATE = {
    "layouts_xml/forms/A.xml": "<root/>",
    "knowledge_base/.check_ignore.txt": "x",
    ".cache/usage_log.jsonl": "x",
    "_contrib/pending/a.md": "chưa duyệt",
    "knowledge_base.zip": "x",
    "PROJECT_MEMORY.md": "x",
}


def put(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def names(folder: Path) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return put(tmp_path / "server", FILES | PRIVATE)


def test_first_install_then_newer_edition(root: Path, tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    out = package.pack(root, tmp_path / "out", send_to="http://may-chu:8765/mcp")
    with zipfile.ZipFile(out) as zf:
        assert set(zf.namelist()) == {*FILES, package.INFO_NAME}  # nothing private goes along
    done = package.install(out, kb)
    assert done["send_to"] == "http://may-chu:8765" and done["packed_at"] and done["removed"] == 0
    assert names(kb) == {*FILES, package.INFO_NAME, ".installed.json"}
    assert package.install(out, kb)["changed"] == 0  # running it twice does no harm

    put(kb, {"knowledge_base/cua_toi.md": "ghi chú riêng"})
    (root / "knowledge_base/standards/old.md").unlink()
    put(root, {"knowledge_base/standards/rules.md": "# Quy tắc\n\n## A\n\nGiá trị mới là 20.\n"})
    done = package.install(package.pack(root, tmp_path / "out"), kb)
    assert done["removed"] == 1 and "20" in (kb / "knowledge_base/standards/rules.md").read_text(encoding="utf-8")
    assert not (kb / "knowledge_base/standards/old.md").exists()
    assert (kb / "knowledge_base/cua_toi.md").is_file()  # the user's own file is not ours to delete


def test_renamed_only_in_letter_case(tmp_path: Path) -> None:
    kb = tmp_path / "kb"
    for n, name in enumerate(("Rules.md", "rules.md")):
        root = put(tmp_path / f"s{n}", {f"knowledge_base/{name}": f"# {n}\n"})
        package.install(package.pack(root, tmp_path / f"o{n}"), kb)
    assert (kb / "knowledge_base/rules.md").read_text(encoding="utf-8") == "# 1\n"


@pytest.mark.parametrize("prefix", ["", "TeamBrain/"])
def test_folder_zipped_by_hand(tmp_path: Path, prefix: str) -> None:
    source = tmp_path / "tay.zip"
    with zipfile.ZipFile(source, "w") as zf:
        for rel, text in (FILES | PRIVATE).items():
            zf.writestr(prefix + rel, text)
    done = package.install(source, tmp_path / "kb")
    assert names(tmp_path / "kb") == {*FILES, ".installed.json"} and "send_to" not in done


@pytest.mark.parametrize(
    "member", ["knowledge_base/../../x.md", "knowledge_base/a.md:hidden", "knowledge_base\\..\\..\\x.md"]
)
def test_unsafe_zip_is_refused_before_anything_is_written(tmp_path: Path, member: str) -> None:
    source = tmp_path / "bad.zip"
    with zipfile.ZipFile(source, "w") as zf:
        zf.writestr("knowledge_base/ok.md", "ok")
        zf.writestr(member, "x")
    with pytest.raises(ValueError, match="không an toàn"):
        package.install(source, tmp_path / "kb")
    assert not (tmp_path / "kb").exists() and not (tmp_path / "x.md").exists()


def test_wrong_files_and_addresses(root: Path, tmp_path: Path) -> None:
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as zf:
        zf.writestr("readme.txt", "x")
    with pytest.raises(ValueError, match="không phải file kho"):
        package.install(other, tmp_path / "kb")
    with pytest.raises(ValueError, match="không phải file zip"):
        package.install(put(tmp_path, {"a.zip": "x"}) / "a.zip", tmp_path / "kb")
    with pytest.raises(ValueError, match="no documents"):
        package.pack(tmp_path / "nothing", tmp_path)
    with pytest.raises(ValueError, match="http"):
        package.pack(root, tmp_path, send_to="may-chu:8765")


def test_commands(root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setattr(server, "_indexer", None)
    monkeypatch.delenv("KB_DB_PATH", raising=False)
    monkeypatch.setenv("KB_DATA_DIR", "")
    monkeypatch.setenv("UV", str(tmp_path / "uv.exe"))  # as when started by uvx
    try:
        server.main(["pack", "--data-dir", str(root), "--out", str(tmp_path), "--send-to", "http://may-chu:8765"])
        assert "give it only to people" in capsys.readouterr().out
        with pytest.raises(SystemExit):  # no package anywhere yet
            monkeypatch.chdir(root)
            server.main(["install"])
        assert "Không thấy file" in capsys.readouterr().err

        home = tmp_path / "home"
        (home / "Downloads").mkdir(parents=True)
        (home / ".cursor").mkdir()
        next(tmp_path.glob("team-brain-kb_*.zip")).rename(home / "Downloads/team-brain-kb_20261225 (1).zip")
        server.main(["install"])
        out = capsys.readouterr().out
        assert "2 tài liệu, 1 skill" in out and "http://may-chu:8765" in out and "đã thêm" in out and "{" not in out
        entry = json.loads((home / ".cursor/mcp.json").read_text(encoding="utf-8"))["mcpServers"]["team-brain-mcp"]
        assert entry["args"][0] == "--offline"  # must start at a customer's site without GitHub
        assert entry["args"][-2:] == ["--data-dir", "~/.team-brain-mcp/kb"]
        assert (home / ".team-brain-mcp/kb/.cache/team_brain.db").is_file()  # ready for the first start

        server.main(["install"])
        assert "đã có sẵn" in (out := capsys.readouterr().out) and "có hiệu lực ngay" in out

        (home / ".cursor/mcp.json").unlink()
        server.main(["install", str(next(home.glob("Downloads/*.zip"))), "--manual"])
        out = capsys.readouterr().out
        assert json.loads(out[out.index("{") :])["mcpServers"]["team-brain-mcp"] == entry
        assert not (home / ".cursor/mcp.json").exists()
        with pytest.raises(SystemExit):
            server.main(["install", str(tmp_path / "khong_co.zip")])
    finally:
        reset_default_syncer()


def test_update_removes_layouts_of_older_packages(root: Path, tmp_path: Path) -> None:
    kb = put(tmp_path / "kb", {"layouts_xml/forms/A.xml": "<root/>", ".installed.json": '["layouts_xml/forms/A.xml"]'})
    assert package.install(package.pack(root, tmp_path / "out"), kb)["removed"] == 1
    assert not (kb / "layouts_xml/forms/A.xml").exists()
