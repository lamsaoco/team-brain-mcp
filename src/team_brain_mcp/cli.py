"""CLI commands (`init`, `pack`, `install`), argument parsing, and starter workspace templates."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
from pathlib import Path
from typing import Any, Callable

from team_brain_mcp import apps, package
from team_brain_mcp.sync import get_default_syncer, reset_default_syncer

DEFAULT_REPO_URL = "https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip"

_STARTER_KB_DOC = """\
---
title: "Hướng dẫn Bắt đầu — Kho Tri thức Team"
summary: "Tài liệu mẫu minh họa cách viết kiến thức nội bộ chuẩn YAML frontmatter, chia mục heading, code mẫu và liên kết [[example_skill]]."
tags: [getting-started, template, knowledge]
keywords: [bat dau, huong dan viet tai lieu, kho tri thuc mau, quy chuan team]
related_to: [example_skill]
---

# Hướng dẫn Bắt đầu — Kho Tri thức Team

Thay thế hoặc bổ sung các file `.md` của riêng team bạn vào thư mục `knowledge_base/`.
Mọi thay đổi sẽ được `team-brain-mcp` tự động nhận diện và lập chỉ mục lại sau khoảng 15 giây mà **không cần khởi động lại AI Client**.

## 1. Cách tổ chức tài liệu hiệu quả
- Mỗi chủ đề viết thành 1 file `.md` (tên file không dấu dạng `snake_case`, ví dụ `sql_standards.md`).
- Chia nhỏ mục bằng `##` / `###` để công cụ tìm kiếm trích đúng đoạn cần đọc.
- Gắn liên kết chéo bằng `[[tên_file_khác]]` (ví dụ [[example_skill]]) để kích hoạt duyệt đồ thị `get_related`.

## 2. Ví dụ khối code mẫu (tìm riêng qua `search_knowledge(code="sql")`)
```sql
-- Ví dụ câu truy vấn chuẩn của team
SELECT id, code, name
FROM my_table
WHERE is_active = TRUE;
```
"""

_STARTER_SKILL_DOC = """\
---
title: "Skill Mẫu: Quy trình Review & Thực thi Chuẩn"
summary: "Mẫu skill hướng dẫn AI Agent làm đúng quy trình từng bước trước khi trả lời hoặc sửa mã nguồn."
when_to_use: "Use as a template or when the user asks to review, check or apply the team standard workflow (quy trinh chuan, review, kiem tra)."
tags: [skill, template, workflow]
depends_on: [getting_started]
---

# Skill Mẫu: Quy trình Review & Thực thi Chuẩn

Khi nhận yêu cầu thuộc phạm vi skill này, AI Agent cần thực hiện theo 3 bước:
1. Tra cứu quy chuẩn liên quan trong `knowledge_base/` (xem [[getting_started]]) trước khi đề xuất giải pháp.
2. Trình bày phương án ngắn gọn, rõ ràng kèm các lưu ý rủi ro.
3. Kiểm chứng lại kết quả trước khi bàn giao cho người dùng.
"""


_STARTER_INSTRUCTIONS = """\
TeamBrain = kho tri thức và bộ quy trình (skills) nội bộ đã được kiểm chứng của team. Luôn ưu tiên tra cứu tại đây trước khi đoán.
BẮT BUỘC:
1. Trước khi thực hiện tác vụ chuyên môn (viết/review code, thiết kế, kiểm thử, triển khai), gọi get_skill(task="<mô tả ngắn>") và làm theo hướng dẫn trả về.
2. Trước khi trả lời về kiến trúc, quy chuẩn, nghiệp vụ nội bộ, gọi search_knowledge → get_chunk / get_related (cần code mẫu thì gọi search_knowledge(code="any")).
3. Nếu kết quả tìm kiếm có recommended_skill, nạp skill đó bằng get_skill trước khi tiếp tục.
4. Khi xác nhận được tri thức còn thiếu hoặc sai: đề nghị người dùng gửi bằng propose_knowledge. Chỉ sửa thẳng kho khi có review_knowledge (người dùng là quản trị kho).
"""

_APP_STATES = {
    "added": "đã thêm",
    "changed": "đã cập nhật",
    "same": "đã có sẵn",
    "other": "giữ nguyên, vì đang dùng một kho khác",
    "failed": "chưa thêm được, hãy dán tay đoạn bên dưới",
}


def _detect_lan_ip() -> str:
    """Detect the primary LAN IPv4 address using stdlib socket (cross-platform)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def _uvx_command() -> str:
    """Full path of uvx: an AI client that was open before uv got installed does not find it by name."""
    found = shutil.which("uvx")
    if not found and (uv := os.environ.get("UV")):  # set by uv for the programs it starts
        beside = Path(uv).with_name("uvx.exe" if os.name == "nt" else "uvx")
        found = str(beside) if beside.is_file() else None
    return Path(found).as_posix() if found else "uvx"


def init_workspace(target_dir: Path, repo_url: str = DEFAULT_REPO_URL) -> dict[str, Any]:
    """Initialize a portable knowledge_base/ + skills/ directory with starter templates."""
    target = target_dir.expanduser().resolve()
    kb_dir = target / "knowledge_base"
    skills_dir = target / "skills"
    kb_dir.mkdir(parents=True, exist_ok=True)
    skills_dir.mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    if not any(kb_dir.rglob("*.md")):
        starter_kb = kb_dir / "getting_started.md"
        starter_kb.write_text(_STARTER_KB_DOC, encoding="utf-8")
        created.append("knowledge_base/getting_started.md")

    if not any(skills_dir.rglob("*.md")):
        starter_skill = skills_dir / "example_skill.md"
        starter_skill.write_text(_STARTER_SKILL_DOC, encoding="utf-8")
        created.append("skills/example_skill.md")

    instructions_file = target / "INSTRUCTIONS.md"
    if not instructions_file.exists():
        instructions_file.write_text(_STARTER_INSTRUCTIONS, encoding="utf-8")
        created.append("INSTRUCTIONS.md")

    data_path_str = target.as_posix()
    mcp_config = {
        "mcpServers": {
            "team-brain-mcp": {
                "command": "uvx",
                "args": [
                    "--from",
                    repo_url,
                    "team-brain-mcp",
                    "--data-dir",
                    data_path_str,
                ],
            }
        }
    }
    return {
        "data_dir": str(target),
        "created": created,
        "mcp_config": mcp_config,
        "lan_command": f'uvx --from {repo_url} team-brain-mcp --lan --data-dir "{data_path_str}"',
    }


def _run_init_cli(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="team-brain-mcp init",
        description="Create a ready-to-use knowledge_base/ + skills/ folder and print MCP JSON config.",
    )
    parser.add_argument(
        "dir",
        nargs="?",
        default=".",
        help="Target folder to initialize (default: current directory).",
    )
    parser.add_argument(
        "--repo-url",
        default=DEFAULT_REPO_URL,
        help=f"Package source for uvx snippet (default: {DEFAULT_REPO_URL}).",
    )
    args = parser.parse_args(argv)
    result = init_workspace(Path(args.dir), repo_url=args.repo_url)

    print("=== team-brain-mcp workspace ready ===")
    print(f"Data directory : {result['data_dir']}")
    if result["created"]:
        print("Created starter files:")
        for rel in result["created"]:
            print(f"  - {rel}")
    else:
        print("Existing Markdown files detected — kept all existing files untouched.")
    print("\n1) Copy this JSON into your AI client (Antigravity / Claude Code / Cursor / VS Code):")
    print(json.dumps(result["mcp_config"], ensure_ascii=False, indent=2))
    print("\n2) Or share this folder with your team over LAN (zero install on teammates' machines):")
    print(f"  {result['lan_command']}")


def _run_pack_cli(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(
        prog="team-brain-mcp pack",
        description="Keeper: put the knowledge base in one zip file to give to colleagues who install it.",
    )
    parser.add_argument("--data-dir", default="", help="Folder with knowledge_base/ and skills/ (default: KB_DATA_DIR).")
    parser.add_argument("--out", default=".", help="Folder for the zip file (default: current directory).")
    parser.add_argument("--send-to", default="", help="Company server that receives change requests: http://<server>:8765")
    parser.add_argument(
        "--with-layouts", action="store_true", help="Also pack layouts_xml/, the export of all screen layouts."
    )
    parser.add_argument("--no-layouts", action="store_true", help=argparse.SUPPRESS)  # the default since 0.8.1
    args = parser.parse_args(argv)
    root = Path(args.data_dir).expanduser().resolve() if args.data_dir else get_default_syncer().active_dir
    try:
        out = package.pack(root, Path(args.out).expanduser().resolve(), args.send_to, layouts=args.with_layouts and not args.no_layouts)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(f"Package : {out} ({out.stat().st_size / 1e6:.1f} MB)")
    print(f"Source  : {root}")
    print("It holds the whole knowledge base: give it only to people who may have it.")


def _run_install_cli(
    argv: list[str],
    rebuild_and_count: Callable[[], list[str]] | None = None,
) -> None:
    parser = argparse.ArgumentParser(
        prog="team-brain-mcp install",
        description="Install the knowledge base from the zip file the keeper gave you and add it to the AI apps "
        "on this computer. Run it again with a newer file to update.",
    )
    parser.add_argument(
        "file",
        nargs="?",
        default="",
        help="The zip file (default: the latest team-brain-kb_*.zip in Downloads, on the Desktop or here).",
    )
    parser.add_argument("--manual", action="store_true", help="Do not touch the AI apps, print the MCP config instead.")
    args = parser.parse_args(argv)
    source = Path(args.file.strip().strip('"')).expanduser() if args.file else package.newest()
    if source is None:
        parser.exit(
            1,
            "Không thấy file team-brain-kb_*.zip trong Downloads, Desktop hay thư mục hiện tại.\n"
            'Lưu file kho vào Downloads rồi chạy lại, hoặc ghi đường dẫn: install "<đường dẫn file>"\n',
        )
    try:
        done = package.install(source)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Chưa cài được: {exc}\n")
    # Build the search index now, so that the AI client starts at once.
    os.environ["KB_DATA_DIR"] = str(done["folder"])
    reset_default_syncer()
    if rebuild_and_count is None:
        from team_brain_mcp import server as _server

        kinds = _server._rebuild_and_count()
    else:
        kinds = rebuild_and_count()

    # Without --offline uvx asks GitHub at every start and fails where it cannot. Run through uvx (UV is
    # set), this command has just filled the cache that --offline needs.
    offline = ["--offline"] if os.environ.get("UV") else []
    folder = "~/.team-brain-mcp/kb"
    server_args = [*offline, "--from", DEFAULT_REPO_URL, apps.NAME, "--data-dir", folder]
    entry = {"command": _uvx_command(), "args": server_args}
    found = [] if args.manual else apps.add_to_apps(entry, folder)

    edition = "/".join(reversed(done.get("packed_at", "")[:10].split("-"))) or "không ghi ngày"
    print(f"Đã cài kho tri thức, bản {edition}: {kinds.count('knowledge_base')} tài liệu, {kinds.count('skills')} skill.")
    print(f"  Từ file : {source}")
    print(f"  Vào     : {done['folder']}")
    if done.get("send_to"):
        print(f"  Đề xuất : tự gửi về {done['send_to']} khi máy này vào được mạng công ty")
    if found:
        print("\nỨng dụng AI trên máy này:")
        for name, state, path in found:
            print(f"  {name:<24} {_APP_STATES[state]}" + (f" ({path})" if state == "failed" else ""))
        if all(state == "same" for _, state, _ in found):  # an update: running servers pick the documents up
            print("\nTài liệu mới có hiệu lực ngay. Ứng dụng nào chưa thấy kho thì thoát hẳn rồi mở lại.")
        else:
            print("\nThoát hẳn các ứng dụng đó rồi mở lại là dùng được.")
            print('Hỏi thử: "Kho team-brain đang có những tài liệu và skill nào?"')
    if not found or any(state == "failed" for _, state, _ in found):
        print('\nThêm đoạn này vào cấu hình MCP của ứng dụng AI:' if args.manual or found else
              "\nKhông thấy ứng dụng AI quen thuộc nào trên máy này. Thêm đoạn này vào cấu hình MCP của ứng dụng:")
        print(json.dumps({"mcpServers": {apps.NAME: entry}}, ensure_ascii=False, indent=2))


def _run_stats_cli(
    argv: list[str],
    build_stats: Callable[[int], dict[str, Any]] | None = None,
) -> None:
    parser = argparse.ArgumentParser(
        prog="team-brain-mcp stats",
        description="Show usage analytics from usage_log.jsonl or open the lightweight HTML dashboard.",
    )
    parser.add_argument("--data-dir", default="", help="Override KB_DATA_DIR folder.")
    parser.add_argument("--days", type=int, default=30, help="Window in days (0 = all time; default: 30).")
    parser.add_argument("--json", action="store_true", help="Print raw JSON stats.")
    parser.add_argument("--open", action="store_true", help="Write .cache/dashboard.html and open in browser.")
    args = parser.parse_args(argv)

    if args.data_dir:
        os.environ["KB_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())
        reset_default_syncer()

    if build_stats is None:
        from team_brain_mcp import server as _server

        _get_stats = _server._build_stats
    else:
        _get_stats = build_stats
    stats = _get_stats(args.days)

    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return

    if args.open:
        import webbrowser
        from team_brain_mcp import dashboard

        windows = {d: (stats if d == args.days else _get_stats(d)) for d in (7, 30, 0)}
        windows.setdefault(args.days, stats)
        out = Path(stats["data_dir"]) / ".cache" / "dashboard.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dashboard.render_dashboard_html(stats, host="", all_windows=windows), encoding="utf-8")
        webbrowser.open(out.as_uri())
        print(f"Đã mở Dashboard tại: {out}")
        return

    label = f"{args.days} ngày gần nhất" if args.days > 0 else "toàn bộ thời gian"
    print(f"=== Team Brain MCP — Thống kê ({label}) ===")
    print(f"Tổng lượt gọi tool : {stats['total_calls']} ({stats['unique_days']} ngày có hoạt động)")
    print(f"Search hit rate    : {stats['hit_rate_pct']}% ({stats['search_total']} tìm, {stats['zero_hit_count']} trắng tay)")
    print(f"Kho tri thức       : {stats['catalog_kb_count']} tài liệu, {stats['catalog_skills_count']} skills ({stats['unread_docs_count']} chưa mở)")
    print(f"Cần bảo trì        : {stats['pending_contrib']} đề xuất chờ duyệt, {len(stats['stale_docs'])} quá hạn >90 ngày")
    if stats["tools"]:
        print("\nTop Tools:")
        for t in stats["tools"][:8]:
            print(f"  - {t['name']:<24} {t['count']:>4} ({t['pct']}%)")
    if stats["hot_docs"]:
        print("\nTop Tài liệu KB nóng nhất:")
        for d in stats["hot_docs"][:8]:
            print(f"  - {d['count']:>4}  {d['doc_id']}")
    if stats["zero_hit_queries"]:
        print("\nCâu hỏi trắng tay (Zero-hit):")
        for z in stats["zero_hit_queries"][:8]:
            print(f"  - ({z['count']}) {z['query']}")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run team-brain-mcp server. Other commands: init (new KB folder), pack and install (KB as a zip file)."
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.environ.get("MCP_TRANSPORT", "stdio"),
        help="MCP transport protocol (default: stdio).",
    )
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Shortcut for LAN team server: sets --transport streamable-http --host 0.0.0.0 and prints client JSON.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("MCP_HOST", "127.0.0.1"),
        help="Bind host for streamable-http transport (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MCP_PORT", "8765")),
        help="Bind port for streamable-http transport (default: 8765).",
    )
    parser.add_argument(
        "--data-dir",
        default="",
        help="Override KB_DATA_DIR path containing knowledge_base/ and skills/.",
    )
    parser.add_argument(
        "--db-path",
        default="",
        help="Override KB_DB_PATH SQLite file location (default: <data_dir>/.cache/team_brain.db).",
    )
    parser.add_argument(
        "--sync-interval",
        type=float,
        default=float(os.environ.get("KB_SYNC_INTERVAL", "15")),
        help="Background sync interval in seconds (0 disables background thread; default: 15).",
    )
    parser.add_argument(
        "--enable-layout-tools",
        action="store_true",
        help="Force-enable the 5 optional BRAVO XML layout tools.",
    )
    parser.add_argument(
        "--disable-layout-tools",
        action="store_true",
        help="Force-disable the 5 optional BRAVO XML layout tools (expose only the 7 core tools).",
    )
    parser.add_argument(
        "--admin",
        action="store_true",
        default=os.environ.get("KB_ADMIN", "").strip().lower() in {"1", "on", "true", "yes"},
        help="Keeper of the knowledge base: expose review_knowledge (stdio only; ignored over HTTP).",
    )
    return parser.parse_args(argv)
