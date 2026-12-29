"""An installed program follows GitHub by itself, and a broken push never replaces the version in use."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from team_brain_mcp import update


@pytest.fixture()
def uvx_install(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """As if uvx had started version 1.9.0 taken from GitHub."""
    origin = {"url": update.DEFAULT_REPO_URL}
    monkeypatch.setenv("UV", "uv")
    monkeypatch.delenv("KB_AUTO_UPDATE", raising=False)
    monkeypatch.setattr(update.metadata, "version", lambda _: "1.9.0")
    monkeypatch.setattr(
        update.metadata, "distribution", lambda _: SimpleNamespace(read_text=lambda _: json.dumps(origin))
    )
    monkeypatch.setattr(update.Path, "home", lambda: tmp_path)
    return origin


def test_only_the_program_taken_from_github_updates_itself(uvx_install, monkeypatch) -> None:
    assert update.enabled()
    monkeypatch.setenv("KB_AUTO_UPDATE", "0")
    assert not update.enabled()
    monkeypatch.delenv("KB_AUTO_UPDATE")
    uvx_install["url"] = "file:///D:/src/team-brain-mcp"
    assert not update.enabled()
    uvx_install["url"] = update.DEFAULT_REPO_URL
    monkeypatch.delenv("UV")
    assert not update.enabled()


def test_a_new_version_is_tried_before_it_replaces_the_one_in_use(uvx_install, monkeypatch) -> None:
    calls: list[str] = []

    def run(command, **kwargs):
        assert kwargs["stdin"] == update.subprocess.DEVNULL and kwargs["capture_output"]  # MCP owns stdin/stdout
        calls.append(command[command.index("--from") + 1])
        return SimpleNamespace(returncode=code, stdout="1.10.0\n", stderr="ImportError: broken")

    monkeypatch.setattr(update.subprocess, "run", run)
    monkeypatch.setattr(update, "_latest", lambda: "1.9.0")
    assert update.check() == "" and calls == []

    monkeypatch.setattr(update, "_latest", lambda: "1.10.0")  # newer than 1.9.0 as numbers, not as text
    code = 1
    with pytest.raises(RuntimeError, match="broken"):
        update.check()
    assert calls == [update.TRIAL_URL]  # the address the AI apps start from was left alone

    calls.clear()
    code = 0
    assert update.check() == "1.10.0"
    assert calls == [update.TRIAL_URL, update.DEFAULT_REPO_URL]


def test_one_check_an_hour_for_the_whole_computer(uvx_install) -> None:
    assert update._due()
    assert not update._due()
