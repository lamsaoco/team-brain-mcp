"""Unit tests for zero-script CLI features: init workspace, --lan flag, and CWD fallback."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from team_brain_mcp import server
from team_brain_mcp.indexer import Indexer
from team_brain_mcp.sync import DataSyncer


def test_init_workspace_creates_starter_templates_and_is_idempotent(tmp_path: Path) -> None:
    res = server.init_workspace(tmp_path)
    kb_file = tmp_path / "knowledge_base" / "getting_started.md"
    skill_file = tmp_path / "skills" / "example_skill.md"

    assert kb_file.is_file()
    assert skill_file.is_file()
    assert set(res["created"]) == {"knowledge_base/getting_started.md", "skills/example_skill.md"}
    assert res["mcp_config"]["mcpServers"]["team-brain-mcp"]["command"] == "uvx"

    # Verify the generated starter docs index cleanly with GraphRAG & Skill routing.
    idx = Indexer(":memory:")
    idx.rebuild(tmp_path)
    catalog = idx.list_catalog()
    assert len(catalog) == 2
    assert idx.find_skills("review quy trinh chuan")
    idx.close()

    # Re-running init must not overwrite existing user files.
    kb_file.write_text("# Custom Team Doc\n", encoding="utf-8")
    res2 = server.init_workspace(tmp_path)
    assert res2["created"] == []
    assert kb_file.read_text(encoding="utf-8") == "# Custom Team Doc\n"


def test_main_init_subcommand_prints_json_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    server.main(["init", str(tmp_path)])
    out = capsys.readouterr().out
    assert "team-brain-mcp workspace ready" in out
    assert '"mcpServers"' in out
    assert '"uvx"' in out

    # Extract and parse the printed JSON block to guarantee it is valid JSON.
    start = out.index("{")
    end = out.rindex("}") + 1
    parsed = json.loads(out[start:end])
    args = parsed["mcpServers"]["team-brain-mcp"]["args"]
    assert "--data-dir" in args
    assert tmp_path.resolve().as_posix() in args


def test_parse_args_lan_flag_and_detect_lan_ip() -> None:
    args = server._parse_args(["--lan", "--port", "9000"])
    assert args.lan is True
    assert args.port == 9000

    ip = server._detect_lan_ip()
    assert re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip)


def test_syncer_falls_back_to_cwd_when_package_dir_has_no_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_pkg_dir = tmp_path / "pkg_cache"
    empty_pkg_dir.mkdir()
    user_kb_dir = tmp_path / "my_kb"
    (user_kb_dir / "knowledge_base").mkdir(parents=True)
    (user_kb_dir / "knowledge_base" / "note.md").write_text("# Note\n", encoding="utf-8")

    monkeypatch.delenv("KB_DATA_DIR", raising=False)
    monkeypatch.delenv("KB_REPO_URL", raising=False)
    monkeypatch.chdir(user_kb_dir)

    syncer = DataSyncer()
    syncer.default_local_dir = empty_pkg_dir
    active_dir, changed = syncer.sync(force=True)
    assert active_dir == user_kb_dir.resolve()
    assert changed is True
