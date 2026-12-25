"""Adding the server to the AI apps of a user, and the page a LAN server shows in a browser."""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from team_brain_mcp import apps, server

FOLDER = "~/.team-brain-mcp/kb"
ENTRY = {"command": "uvx", "args": ["--offline", "team-brain-mcp", "--data-dir", FOLDER]}
KEEPER = {"command": "uvx", "args": ["team-brain-mcp", "--data-dir", "D:/TeamBrain", "--admin"]}


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


def put(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def add(entry: dict = ENTRY) -> dict[str, str]:
    return {name: state for name, state, _ in apps.add_to_apps(entry, FOLDER)}


def servers(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))["mcpServers"]


def test_no_app_on_the_computer(home: Path) -> None:
    assert add() == {} and list(home.iterdir()) == []


def test_every_app_gets_the_entry_and_keeps_its_own_settings(home: Path) -> None:
    cut_emoji = '{"history": "Ti\u1ebfng Vi\u1ec7t \\ud83d", "mcpServers": {"khac": {"command": "x"}}}'
    claude = put(home / ".claude.json", cut_emoji)
    antigravity = put(home / ".gemini/config/mcp_config.json")  # the app creates it empty
    (home / ".cursor").mkdir()
    put(home / "AppData/Local/Packages/Claude_x/LocalCache/Roaming/Claude/.user-data-left.claude_x")
    desktop = put(home / "AppData/Local/Claude-Data/claude_x/claude_desktop_config.json", '\ufeff{"a": 1}')
    (home / ".copilot").mkdir()
    codex = put(home / ".codex/config.toml", 'model = "gpt"\n\n[mcp_servers.khac]\ncommand = "x"')

    done = add()
    assert list(done) == ["Claude Code", "Antigravity", "Cursor", "Claude Desktop", "VS Code (GitHub Copilot)", "Codex"]
    assert set(done.values()) == {"added"}
    assert servers(claude) == {"khac": {"command": "x"}, apps.NAME: {"type": "stdio", **ENTRY}}
    assert json.loads(claude.read_text(encoding="utf-8"))["history"] == "Tiếng Việt \ud83d"
    assert (home / ".claude.json.team-brain.bak").read_text(encoding="utf-8") == cut_emoji
    assert servers(antigravity) == servers(home / ".cursor/mcp.json") == {apps.NAME: ENTRY}
    assert servers(desktop) == {apps.NAME: ENTRY} and json.loads(desktop.read_text(encoding="utf-8"))["a"] == 1
    assert servers(home / ".copilot/mcp-config.json")[apps.NAME]["tools"] == ["*"]
    toml = codex.read_text(encoding="utf-8")
    assert toml.startswith('model = "gpt"\n\n[mcp_servers.khac]\ncommand = "x"\n\n[mcp_servers.team-brain-mcp]\n')
    tomllib = pytest.importorskip("tomllib")  # Python 3.11
    assert tomllib.loads(toml)["mcp_servers"] == {"khac": {"command": "x"}, apps.NAME: ENTRY}

    before = {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}
    assert set(add().values()) == {"same"}  # an update of the documents leaves the apps alone
    assert before == {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}


@pytest.mark.parametrize(
    ("old", "state"),
    [
        ({"serverUrl": "http://may-chu:8765/mcp"}, "changed"),  # from the LAN link to the own copy
        ({"command": "uvx", "args": ["team-brain-mcp", "--data-dir", FOLDER]}, "changed"),
        (KEEPER, "other"),
        ({"command": "docker"}, "other"),
    ],
)
def test_an_entry_that_is_already_there(home: Path, old: dict, state: str) -> None:
    config = put(home / ".cursor/mcp.json", json.dumps({"mcpServers": {apps.NAME: old}}))
    assert add() == {"Cursor": state}
    assert servers(config)[apps.NAME] == (ENTRY if state == "changed" else old)


@pytest.mark.parametrize("text", ['{"mcpServers": {}, // ghi chú\n}', "[]", '{"mcpServers": []}'])
def test_settings_that_cannot_be_edited_safely_stay_untouched(home: Path, text: str) -> None:
    config = put(home / ".cursor/mcp.json", text)
    (home / ".copilot").mkdir()
    assert add() == {"Cursor": "failed", "VS Code (GitHub Copilot)": "added"}  # one bad file does not stop the rest
    assert config.read_text(encoding="utf-8") == text and len(list((home / ".cursor").iterdir())) == 1


def test_page_of_the_lan_server() -> None:
    from starlette.testclient import TestClient

    client = TestClient(server.mcp.streamable_http_app())
    page = client.get("/", headers={"host": "may-chu:8765"})
    url = "http://may-chu:8765/mcp"
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert f"claude mcp add --transport http --scope user team-brain-mcp {url}" in page.text
    assert "$" not in page.text  # every placeholder is filled in
    links = dict(re.findall(r'href="(\w+):([^"]+)"', page.text.replace("&amp;", "&")))
    assert json.loads(unquote(links["vscode"].split("?")[1])) == {"name": apps.NAME, "type": "http", "url": url}
    query = parse_qs(urlsplit("cursor:" + links["cursor"]).query)
    assert query["name"] == [apps.NAME] and json.loads(base64.b64decode(query["config"][0])) == {"url": url}
    assert "<b>" not in apps.setup_page("<b>x")
    browser = {"host": "may-chu:8765", "accept": "text/html,*/*;q=0.8"}
    assert client.get("/mcp", headers=browser).text == page.text  # whichever address was passed on
    assert client.get("/khac", headers=browser).status_code == 404
