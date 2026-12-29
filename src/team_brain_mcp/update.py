"""Personal install: follow the program on GitHub without the user doing anything.

`install` starts the server with `uvx --offline`, so it opens without a network but never sees a new
version by itself. While the server runs, a daemon thread refreshes the uv cache; the next start of the
AI app then opens the new version. A higher `version` in pyproject.toml is what releases an update.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from importlib import metadata
from pathlib import Path

from team_brain_mcp.cli import DEFAULT_REPO_URL

PACKAGE = "team-brain-mcp"
VERSION_URL = "https://raw.githubusercontent.com/lamsaoco/team-brain-mcp/main/pyproject.toml"
# The same file under another address. uv caches per address, so a broken version stops here and the one
# in use stays: once uv has refreshed DEFAULT_REPO_URL there is no way back.
TRIAL_URL = "https://github.com/lamsaoco/team-brain-mcp/archive/main.zip"
CHECK_SECONDS = 3600
UV_TIMEOUT = 600


def _number(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _stamp() -> Path:
    return Path.home() / ".team-brain-mcp" / "update_check"


def enabled() -> bool:
    """Only for the program that uvx took from GitHub; never for a source folder or `uv tool install`."""
    if os.environ.get("KB_AUTO_UPDATE", "").strip().lower() in {"0", "off", "false", "no"}:
        return False
    if not os.environ.get("UV"):  # set by uvx for the programs it starts
        return False
    try:
        origin = json.loads(metadata.distribution(PACKAGE).read_text("direct_url.json") or "{}")
    except (metadata.PackageNotFoundError, ValueError):
        return False
    return origin.get("url") == DEFAULT_REPO_URL


def _latest() -> str:
    with urllib.request.urlopen(VERSION_URL, timeout=15) as resp:
        found = re.search(r'^version\s*=\s*"([^"]+)"', resp.read().decode("utf-8"), re.MULTILINE)
    if not found:
        raise ValueError("no version in pyproject.toml")
    return found.group(1)


def _fetch(url: str) -> str:
    """Have uv download, build and start the program from url; returns the version it reports."""
    done = subprocess.run(
        [os.environ["UV"], "tool", "run", "--refresh-package", PACKAGE, "--from", url, PACKAGE, "--version"],
        stdin=subprocess.DEVNULL,  # stdin and stdout belong to the MCP connection
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=UV_TIMEOUT,
        env={"UV_SYSTEM_CERTS": "1", **os.environ},  # company networks often have their own certificate
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode != 0:
        raise RuntimeError((done.stderr.strip().splitlines() or ["uv failed"])[-1])
    return done.stdout.strip()


def check() -> str:
    """Get a newer version ready for the next start. Returns it, or "" when there is nothing to do."""
    current = _number(metadata.version(PACKAGE))
    if _number(_latest()) <= current or _number(_fetch(TRIAL_URL)) <= current:
        return ""
    return _fetch(DEFAULT_REPO_URL)


def _due() -> bool:
    """Several AI apps start their own server: one check an hour is enough for the whole computer."""
    stamp = _stamp()
    try:
        # abs: on Windows a file just touched can be some milliseconds ahead of time.time()
        if abs(time.time() - stamp.stat().st_mtime) < CHECK_SECONDS:
            return False
    except OSError:
        pass
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    except OSError:
        pass
    return True


def start() -> None:
    """Check now and every hour in a daemon thread, until a new version is ready."""
    if not enabled():
        return

    def worker() -> None:
        while True:
            if _due():
                try:
                    if version := check():
                        print(f"[team-brain-mcp] {version} is ready for the next start.", file=sys.stderr)
                        return
                except Exception as exc:  # offline, GitHub blocked, broken version: keep what works
                    print(f"[team-brain-mcp] No update: {exc}", file=sys.stderr)
            time.sleep(CHECK_SECONDS + 1)

    threading.Thread(target=worker, name="team-brain-update", daemon=True).start()
