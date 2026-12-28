"""Unit tests for zero-script CLI features: init workspace, --lan flag, and CWD fallback."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from team_brain_mcp import server
from team_brain_mcp.indexer import Indexer, _build_query_plan
from team_brain_mcp.sync import DataSyncer


def test_init_workspace_creates_starter_templates_and_is_idempotent(tmp_path: Path) -> None:
    res = server.init_workspace(tmp_path)
    kb_file = tmp_path / "knowledge_base" / "getting_started.md"
    skill_file = tmp_path / "skills" / "example_skill.md"
    inst_file = tmp_path / "INSTRUCTIONS.md"

    assert kb_file.is_file()
    assert skill_file.is_file()
    assert inst_file.is_file()
    assert set(res["created"]) == {
        "knowledge_base/getting_started.md",
        "skills/example_skill.md",
        "INSTRUCTIONS.md",
    }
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


def test_load_and_apply_custom_instructions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KB_INSTRUCTIONS_FILE", raising=False)
    assert "BRAVO" not in server.DEFAULT_SERVER_INSTRUCTIONS
    assert server.load_server_instructions(tmp_path) == server.DEFAULT_SERVER_INSTRUCTIONS

    custom_file = tmp_path / "INSTRUCTIONS.md"
    custom_file.write_text("Custom Team Rules: always check docs first.", encoding="utf-8")
    loaded = server.load_server_instructions(tmp_path)
    assert loaded == "Custom Team Rules: always check docs first."

    env_file = tmp_path / "override.md"
    env_file.write_text("Env Override Instructions", encoding="utf-8")
    monkeypatch.setenv("KB_INSTRUCTIONS_FILE", str(env_file))
    assert server.load_server_instructions(tmp_path) == "Env Override Instructions"


def test_custom_synonyms_yaml_improves_search(tmp_path: Path) -> None:
    kb = tmp_path / "knowledge_base"
    kb.mkdir(parents=True)
    (kb / "billing.md").write_text(
        "---\ntitle: Invoice Policy\nsummary: Rules for customer billing\n---\n\n# Invoice Policy\n\n## Rules\nIssue invoices after payment.\n",
        encoding="utf-8",
    )
    (tmp_path / "synonyms.yaml").write_text(
        'phrases:\n  "xuat bill": ["invoice"]\ntokens:\n  kh: ["customer"]\n',
        encoding="utf-8",
    )

    idx = Indexer(":memory:")
    idx.rebuild(tmp_path)
    hits = idx.search_chunks("xuat bill cho kh", limit=3)
    assert hits and hits[0]["doc_id"] == "knowledge_base/billing.md"
    idx.close()


def test_phrase_synonyms_match_whole_words_only() -> None:
    plan = lambda q: _build_query_plan(q, phrase_synonyms={"no cu": ["debt"]}, token_synonyms={})[1]  # noqa: E731
    assert "debt" in plan("Nợ cũ, xem ở đâu")
    assert "debt" not in plan("no cua khach")


def test_should_enable_layout_tools_auto_and_flags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENABLE_LAYOUT_TOOLS", raising=False)
    monkeypatch.delenv("LAYOUTS_XML_DIR", raising=False)
    monkeypatch.setattr(server.layout_tools, "resolve_layouts_dir", lambda extra=None: None)

    assert server._should_enable_layout_tools(tmp_path) is False
    assert server._should_enable_layout_tools(tmp_path, enable_flag=True) is True
    (tmp_path / "INSTRUCTIONS.md").write_text("Layout work: use layout_decode.", encoding="utf-8")
    assert server._should_enable_layout_tools(tmp_path) is True  # no export, but the team works on layouts
    removed: list[str] = []
    monkeypatch.setattr(server.mcp, "remove_tool", removed.append)
    assert server._configure_layout_tools(tmp_path) is True and removed == ["find_layout_examples"]
    (tmp_path / "INSTRUCTIONS.md").unlink()

    monkeypatch.setenv("ENABLE_LAYOUT_TOOLS", "1")
    assert server._should_enable_layout_tools(tmp_path) is True
    assert server._should_enable_layout_tools(tmp_path, disable_flag=True) is False

    monkeypatch.setenv("ENABLE_LAYOUT_TOOLS", "0")
    assert server._should_enable_layout_tools(tmp_path) is False


def test_usage_log_rotates_when_exceeding_max_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log_file = tmp_path / "usage_log.jsonl"
    monkeypatch.setenv("KB_USAGE_LOG", str(log_file))
    monkeypatch.setenv("KB_USAGE_LOG_MAX_BYTES", "120")

    server._log_usage("search_knowledge", query="first long query string to fill log size")
    server._log_usage("search_knowledge", query="second long query string to trigger rotation")
    server._log_usage("search_knowledge", query="third query after rotation")

    rotated = tmp_path / "usage_log.jsonl.1"
    assert rotated.is_file()
    assert log_file.is_file()
    assert "first long query" in rotated.read_text(encoding="utf-8")
    assert "third query" in log_file.read_text(encoding="utf-8")
