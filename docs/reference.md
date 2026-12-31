# Tra cứu lệnh, công cụ, cấu hình

← [README](../README.md) · Dành cho **người quản trị và lập trình viên**

**Mục đích:** tra nhanh một tham số. Hướng dẫn từng bước nằm ở [Cài đặt](client_setup.md), [Mở kho qua LAN](server_setup.md), [Quản trị kho](admin_guide.md).

Mục: [1. Lệnh](#1-lệnh) · [2. Công cụ MCP](#2-công-cụ-mcp) · [3. Biến môi trường](#3-biến-môi-trường) · [4. File nằm ở đâu](#4-file-nằm-ở-đâu) · [5. Cấu hình của từng ứng dụng AI](#5-cấu-hình-của-từng-ứng-dụng-ai)

## Prompt cho AI Agent

**Đổi kho, hoặc chạy nhiều kho cùng lúc:**

```text
Sửa cấu hình MCP team-brain-mcp trên ứng dụng AI này. Chọn một:
(A) Đổi `--data-dir` sang "<ĐƯỜNG DẪN>".
(B) Giữ kho cũ, thêm MCP mới tên "team-brain-<TÊN>" với `--data-dir` là "<ĐƯỜNG DẪN>".
Sao lưu file cấu hình trước khi sửa, giữ nguyên các MCP khác, rồi nhắc tôi tải lại MCP.
```

## 1. Lệnh

Chạy thẳng không cần cài: `uvx --from <LINK> team-brain-mcp <lệnh>`. Hoặc cài hẳn bằng `uv tool install <LINK>` rồi chỉ gõ `team-brain-mcp <lệnh>`. `<LINK>` là `https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip`.

| Lệnh | Tác dụng |
|---|---|
| `install [FILE.zip] [--manual]` | Cài hoặc cập nhật kho, tự thêm vào ứng dụng AI. Không ghi file thì lấy `team-brain-kb_*.zip` mới nhất trong Downloads, Desktop hoặc thư mục hiện tại. `--manual` chỉ in cấu hình |
| `pack --data-dir <KHO>` | Đóng gói kho thành file zip. `--out <THƯ MỤC>` nơi đặt file, `--send-to http://<SERVER>:8765` máy LAN nhận đề xuất |
| `init <THƯ MỤC>` | Tạo kho mới có file mẫu, in cấu hình |
| `--lan --data-dir <KHO>` | Mở cho mạng LAN, in link |
| `stats --data-dir <KHO>` | Thống kê sử dụng. `--open` mở dashboard trên trình duyệt, `--days <SỐ NGÀY>` chọn kỳ (mặc định `30`, `0` là tất cả), `--json` in dữ liệu thô |
| `--data-dir <KHO>` | Chạy cho ứng dụng AI trên máy này (ứng dụng tự gọi) |

| Tham số khi chạy | Mặc định | Ý nghĩa |
|---|---|---|
| `--port` | `8765` | Cổng khi mở LAN |
| `--admin` | tắt | Mở công cụ duyệt. Không có tác dụng khi mở LAN |
| `--sync-interval` | `15` | Số giây giữa hai lần kiểm tra kho thay đổi, `0` để tắt |
| `--db-path` | `<KHO>/.cache/team_brain.db` | Nơi đặt chỉ mục |
| `--enable-layout-tools`, `--disable-layout-tools` | tự động | Bật hoặc ẩn 4 công cụ layout |
| `--transport`, `--host` | `stdio`, `127.0.0.1` | `--lan` tự đặt thành `streamable-http`, `0.0.0.0` |

Khi mở LAN, xem thống kê ở `http://<SERVER>:8765/stats`, dữ liệu thô ở `/stats.json`, thêm `?days=<SỐ NGÀY>` để chọn kỳ.

`uvx` hỏi GitHub mỗi lần chạy, mất mạng thì lỗi. Thêm `--offline` để dùng bản đã tải, `--refresh` để lấy bản mới nhất. Cấu hình do `install` ghi đã có `--offline`; chương trình tự tải bản mới ở nền, mỗi giờ kiểm tra tối đa một lần. `--version` in số phiên bản.

## 2. Công cụ MCP

| Công cụ | Tham số | Tác dụng |
|---|---|---|
| `get_skill` | `task` | Chọn quy trình khớp nhất, trả toàn văn kèm tài liệu liên quan |
| `list_catalog` | `category?`, `tag?`, `detail=False` | Liệt kê tài liệu và skill |
| `search_knowledge` | `query`, `category?`, `tag?`, `limit=5`, `code?` | Tìm theo từng mục, có dấu hay không dấu. Kèm `recommended_skill` khi khớp. Gõ đúng tên bảng thì kèm `table_columns`: đủ danh sách cột, tối đa 2 bảng. `code="sql"` (hoặc `xml`, `any`…) trả về khối code mẫu |
| `get_chunk` | `chunk_id`, `context=0` | Đọc một mục, `context=1..3` để lấy thêm mục liền kề. Kèm `see_also`: các tài liệu mà bài đó khai trong `depends_on`, `related_to` |
| `read_document` | `doc_id` | Đọc cả file |
| `propose_knowledge` | `title`, `content`, `reason`, `target_doc`, `section?`, `old_text?`, `evidence?`, `author?` | Gửi đề xuất, không sửa kho. Tự che mật khẩu. Qua LAN bắt buộc `author`. Ẩn khi chạy với `--admin` |
| `my_knowledge_requests` | `author?`, `sent=False` | Xuất file kinh nghiệm, xem kết quả duyệt. Ẩn khi chạy với `--admin` |
| `review_knowledge` | `action`, `ids?`, `note?`, `source?` | `list`, `show`, `import`, `accept`, `reject`. Chỉ có khi chạy với `--admin` |

**Layout BRAVO 10R2** (hiện khi `INSTRUCTIONS.md` của kho nhắc tới `layout_decode`). Công cụ không giữ layout nào và không tự kết nối DB: AI đọc layout hiện tại bằng MCP `postgres`, rồi đưa kết quả vào đây:

| Công cụ | Tác dụng |
|---|---|
| `layout_decode`, `layout_encode` | Giải nén, đóng gói `b00layoutdata` |
| `layout_lint` | Kiểm lỗi XML sau khi sửa |
| `gen_registration_sql` | Sinh script UP/REVERT đăng ký chức năng mới |

Khi chạy trên máy cá nhân, các công cụ layout nhận thẳng **đường dẫn file tuyệt đối**, AI không phải chép XML hay base64:

| Công cụ | Đọc từ file | Ghi ra file |
|---|---|---|
| `layout_decode` | `path`: file chứa giá trị, kể cả file kết quả truy vấn có nhiều layout | `out_path` (`.xml`). Nhiều layout thì thêm `_1`, `_2`…, mục `row` cho biết là layout nào. Tối đa 20 layout mỗi lần |
| `layout_lint` | `path`, `datasource_path` | |
| `layout_encode` | `path` | `out_path` (`.b64`, `.txt`) |
| `gen_registration_sql` | `path` trong từng mục của `layouts` | `out_dir` (các file `.sql`) |

File đã có thì không bị ghi đè, trừ khi truyền `overwrite=True`. Qua link LAN không dùng được đường dẫn file, vì máy chủ không thấy file của bạn.

Trong Claude Code có thể gõ `/mcp__team-brain-mcp__apply_skill <mô tả việc>`. Resource: `skill://{name}`, `teambrain://skills`.

## 3. Biến môi trường

Phần lớn không cần đặt, vì tham số ở mục 1 đã đủ.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `KB_DATA_DIR`, `KB_DB_PATH`, `KB_SYNC_INTERVAL`, `KB_ADMIN` | | Như `--data-dir`, `--db-path`, `--sync-interval`, `--admin` |
| `MCP_TRANSPORT`, `MCP_HOST`, `MCP_PORT`, `ENABLE_LAYOUT_TOOLS` | | Như tham số cùng tên |
| `KB_INSTRUCTIONS_FILE` | `<KHO>/INSTRUCTIONS.md` | File luật chung cho AI |
| `KB_CONTRIB_DIR` | xem mục 4 | Nơi lưu đề xuất |
| `KB_USER` | tài khoản máy | Tên ghi trên đề xuất |
| `KB_USAGE_LOG` | cạnh file chỉ mục | Nhật ký tra cứu, nguồn số liệu của `stats`. `0` để tắt |
| `KB_AUTO_UPDATE` | bật | `0` để tắt tự cập nhật chương trình |
| `KB_SYNC_COOLDOWN` | `5` | Số giây tối thiểu giữa hai lần quét thư mục |
| `KB_REPO_URL`, `KB_CACHE_DIR` | tắt | Lấy kho từ một Git riêng thay cho `--data-dir`, và nơi lưu bản sao |

## 4. File nằm ở đâu

| Đường dẫn | Nội dung |
|---|---|
| `<KHO>/_contrib/` | Đề xuất: `pending/`, `accepted/`, `rejected/`, `replaced/` (bản cũ trước khi gộp) |
| `<KHO>/.cache/team_brain.db` | Chỉ mục, xóa được, tự tạo lại |
| `<KHO>/.cache/usage_log.jsonl` | Nhật ký: thời điểm, công cụ, câu hỏi, số kết quả. Không ghi ai hỏi |
| `~/.team-brain-mcp/kb/` | Kho cài bằng `install`. Đừng sửa ở đây, lần cập nhật sau sẽ ghi đè |
| `~/.team-brain-mcp/contrib/` | Đề xuất của người dùng, file `KINH_NGHIEM_*.md` |
| `~/.cache/team-brain-mcp/` | Chỉ mục khi kho nằm trên mạng hoặc thư mục chỉ đọc |

**Gỡ:** xóa mục `team-brain-mcp` trong cấu hình ứng dụng AI và thư mục `~/.team-brain-mcp`. `~` là `C:\Users\<TÊN>`.

## 5. Cấu hình của từng ứng dụng AI

Lệnh `install` và trang mở từ link LAN đã làm sẵn phần này. Chỉ cần khi tự dán tay vào mục `"mcpServers"`:

| Ứng dụng | File | Mục `team-brain-mcp` khi dùng link |
|---|---|---|
| Claude Code | `~/.claude.json` | `{ "type": "http", "url": "http://<SERVER>:8765/mcp" }` |
| Antigravity | `~/.gemini/config/mcp_config.json` | `{ "serverUrl": "http://<SERVER>:8765/mcp" }` |
| Cursor | `~/.cursor/mcp.json` | `{ "url": "http://<SERVER>:8765/mcp" }` |
| VS Code (Copilot) | `~/.copilot/mcp-config.json` | `{ "type": "http", "url": "http://<SERVER>:8765/mcp", "tools": ["*"] }` |
| Claude Desktop | Bản cài từ Store: `%LOCALAPPDATA%\Claude-Data\claude_…\claude_desktop_config.json`. Bản khác: `%APPDATA%\Claude\claude_desktop_config.json` | Không dùng được link LAN |
| Codex | `~/.codex/config.toml` | `[mcp_servers.team-brain-mcp]`, dòng dưới: `url = "http://<SERVER>:8765/mcp"` |

Khi cài từ file kho, lấy nội dung mục bằng `install --manual`. VS Code cần thêm `"type": "stdio", "tools": ["*"]`.
