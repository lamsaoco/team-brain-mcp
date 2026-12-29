"""Put this server into the AI apps, so that installing stays one step.

- `add_to_apps`: `team-brain-mcp install` writes the entry into the settings of every AI app it finds.
- `SetupPage`: what a colleague sees on opening the address of the LAN server in a browser.
"""

from __future__ import annotations

import base64
import html
import json
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from string import Template
from typing import Any
from urllib.parse import quote

from team_brain_mcp.package import _write

NAME = "team-brain-mcp"


# -- on the user's computer ------------------------------------------------------


def _claude_desktop(home: Path) -> Path | None:
    """The Store edition on Windows has moved its settings twice; it leaves a marker in the folder it left."""
    for pattern in (
        "AppData/Local/Claude-Data/claude_*",
        "AppData/Local/Packages/Claude_*/LocalCache/Roaming/Claude",
        "AppData/Roaming/Claude",
        "Library/Application Support/Claude",
    ):
        for folder in home.glob(pattern):
            if not any(folder.glob(".user-data-left*")):
                return folder / "claude_desktop_config.json"
    return None


def _found() -> Iterator[tuple[str, Path, dict[str, Any]]]:
    """AI apps on this computer: name, settings file, fields it wants besides command and args."""
    home = Path.home()
    if (home / ".claude.json").is_file():
        yield "Claude Code", home / ".claude.json", {"type": "stdio"}
    if (home / ".gemini/config").is_dir() or any((home / ".gemini").glob("antigravity*")):
        yield "Antigravity", home / ".gemini/config/mcp_config.json", {}
    if (home / ".cursor").is_dir():
        yield "Cursor", home / ".cursor/mcp.json", {}
    if desktop := _claude_desktop(home):
        yield "Claude Desktop", desktop, {}
    if (home / ".copilot").is_dir():
        yield "VS Code (GitHub Copilot)", home / ".copilot/mcp-config.json", {"type": "stdio", "tools": ["*"]}
    if (home / ".codex").is_dir():
        yield "Codex", home / ".codex/config.toml", {}


def _add(path: Path, entry: dict[str, Any], folder: str) -> str:
    """Write the entry into one settings file; everything else in it stays, with a copy kept beside it."""
    path = path.resolve()  # a linked settings file stays a link
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    old: Any = None
    if path.suffix == ".toml":
        if re.search(rf'(?m)^\s*\[mcp_servers\."?{NAME}"?\]', text):
            return "same" if folder in text else "other"
        lines = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in entry.items()]
        new = text.rstrip() + "\n" * 2 * bool(text.strip()) + "\n".join([f"[mcp_servers.{NAME}]", *lines]) + "\n"
    else:
        data = json.loads(text) if text.strip() else {}
        servers = data.setdefault("mcpServers", {}) if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            raise ValueError(f"{path}: no place for mcpServers")
        old = servers.get(NAME)
        if isinstance(old, dict):
            if all(old.get(key) == value for key, value in entry.items()):
                return "same"
            if not {"url", "serverUrl"} & set(old) and folder not in (old.get("args") or []):
                return "other"  # the keeper's own folder, or another knowledge base
        servers[NAME] = entry
        new = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if text:
        shutil.copy2(path, path.with_name(path.name + ".team-brain.bak"))
    # Half an emoji, as chat apps store it when cutting text, has no UTF-8 form: keep it as the \ud83d it was.
    _write(path, new.encode("utf-8", "backslashreplace"))
    return "changed" if old is not None else "added"


def add_to_apps(entry: dict[str, Any], folder: str) -> list[tuple[str, str, Path]]:
    """(app, added | changed | same | other | failed, settings file) for each AI app on this computer.

    `folder` is the data folder in the entry: an entry with another folder is somebody's choice and stays.
    """
    done = []
    for name, path, extra in _found():
        try:
            state = _add(path, {**extra, **entry}, folder)
        except (OSError, ValueError):  # locked, or not plain JSON: the user pastes it by hand
            state = "failed"
        done.append((name, state, path))
    return done


# -- on the LAN server -----------------------------------------------------------

_PAGE = Template("""<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kho tri thức team-brain</title>
<style>
:root { color-scheme: light dark }
body { font: 16px/1.6 "Segoe UI", system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem }
h1 { font-size: 1.5rem } h2 { font-size: 1.15rem; margin-top: 2rem } h3 { font-size: 1rem; margin: 1.2rem 0 .3rem }
p { margin: .3rem 0 }
pre { background: #8882; padding: .6rem .8rem; border-radius: 6px; white-space: pre-wrap; overflow-wrap: anywhere; margin: .3rem 0 }
button, a.nut { font: inherit; font-size: .9rem; display: inline-block; padding: .3rem .9rem; border: 1px solid #8886;
  border-radius: 6px; background: #8881; color: inherit; text-decoration: none; cursor: pointer }
</style>
<h1>Kho tri thức của team đang chạy</h1>
<p>Thêm kho vào ứng dụng AI của bạn bằng một trong các cách dưới đây, rồi mở lại ứng dụng. Không phải cài gì.</p>

<h2>Nhờ AI làm hộ</h2>
<p>Dán đoạn này vào khung chat của ứng dụng AI:</p>
<pre>Hãy thêm MCP server "$name" (loại HTTP) vào ứng dụng AI này, địa chỉ: $url
Sao lưu file cấu hình MCP trước khi sửa, giữ nguyên các MCP khác, viết đúng cú pháp của ứng dụng này.
Xong thì hướng dẫn tôi mở lại ứng dụng, rồi gọi thử công cụ list_catalog để xác nhận.</pre>

<h2>Hoặc tự thêm</h2>
<h3>Claude Code</h3>
<pre>claude mcp add --transport http --scope user $name $url</pre>
<h3>Cursor</h3>
<p><a class="nut" href="$cursor">Thêm vào Cursor</a></p>
<h3>VS Code (GitHub Copilot)</h3>
<p><a class="nut" href="$vscode">Thêm vào VS Code</a></p>
<h3>Antigravity</h3>
<p>Thêm vào mục <code>"mcpServers"</code> trong file <code>.gemini\\config\\mcp_config.json</code> ở thư mục người dùng:</p>
<pre>"$name": { "serverUrl": "$url" }</pre>
<h3>Codex</h3>
<pre>codex mcp add $name --url $url</pre>
<h3>Claude Desktop</h3>
<p>Ứng dụng này không vào được mạng nội bộ. Hãy xin người quản trị file kho để cài trên máy.</p>
<h3>Ứng dụng khác</h3>
<p>Thêm một MCP server loại HTTP với địa chỉ:</p>
<pre>$url</pre>

<h2>Dùng thử</h2>
<p>Mở lại ứng dụng AI rồi hỏi: "Kho team-brain đang có những tài liệu và skill nào?"</p>
<p style="margin-top:24px;font-size:13px;color:#6b7280"><a href="/stats">Xem thống kê sử dụng (Dashboard)</a></p>
<script>
document.querySelectorAll("pre").forEach(function (box) {
  var button = document.createElement("button");
  button.textContent = "Chép";
  button.onclick = function () {  // navigator.clipboard is not there on plain http
    getSelection().selectAllChildren(box);
    button.textContent = document.execCommand("copy") ? "Đã chép" : "Bấm Ctrl+C";
  };
  box.after(button);
});
</script>
</html>
""")


def setup_page(host: str) -> str:
    """How to add the server to each AI app, with the address by which this visitor reached it."""
    url = f"http://{host}/mcp"
    config = base64.b64encode(json.dumps({"url": url}).encode("utf-8")).decode("ascii")
    values = {
        "name": NAME,
        "url": url,
        "cursor": f"cursor://anysphere.cursor-deeplink/mcp/install?name={NAME}&config={quote(config, safe='')}",
        "vscode": "vscode:mcp/install?" + quote(json.dumps({"name": NAME, "type": "http", "url": url}), safe=""),
    }
    return _PAGE.substitute({key: html.escape(value) for key, value in values.items()})


class SetupPage:
    """ASGI layer: browsers get the setup page (or /stats dashboard); MCP clients pass through."""

    def __init__(self, app: Any, stats_provider: Any = None) -> None:
        self.app = app
        self.stats_provider = stats_provider

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["method"] == "GET":
            path = scope["path"].rstrip("/")
            if path in ("/stats", "/stats.json") and self.stats_provider is not None:
                from urllib.parse import parse_qs

                from starlette.responses import HTMLResponse, JSONResponse

                from team_brain_mcp import dashboard

                headers = {key.decode("latin-1"): value.decode("latin-1") for key, value in scope["headers"]}
                qs = parse_qs(scope.get("query_string", b"").decode("latin-1"))
                try:
                    days = max(0, min(3650, int(qs.get("days", ["30"])[0])))
                except ValueError:
                    days = 30
                stats = self.stats_provider(days)
                if path == "/stats.json":
                    await JSONResponse(stats)(scope, receive, send)
                else:
                    windows = {d: (stats if d == days else self.stats_provider(d)) for d in (7, 30, 0)}
                    windows.setdefault(days, stats)
                    await HTMLResponse(
                        dashboard.render_dashboard_html(stats, headers.get("host", ""), all_windows=windows),
                        headers={"Cache-Control": "no-store"},  # a browser must not keep the page of an older version
                    )(scope, receive, send)
                return
            if path in ("", "/mcp"):
                headers = {key.decode("latin-1"): value.decode("latin-1") for key, value in scope["headers"]}
                if scope["path"] == "/" or "text/html" in headers.get("accept", ""):
                    from starlette.responses import HTMLResponse

                    await HTMLResponse(setup_page(headers.get("host", "")))(scope, receive, send)
                    return
        await self.app(scope, receive, send)
