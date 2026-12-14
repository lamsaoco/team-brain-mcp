# Quy chuẩn Biên soạn KB, Cấu hình Nâng cao & Tham chiếu MCP Tools

← [Quay lại README chính](../README.md)

- [1. Quy chuẩn tổ chức dữ liệu & viết tài liệu Markdown (`knowledge_base/` & `skills/`)](#1-quy-chuẩn-tổ-chức-dữ-liệu--viết-tài-liệu-markdown-knowledge_base--skills)
- [2. Tài liệu chi tiết 12 MCP Tools, Prompt & Resource](#2-tài-liệu-chi-tiết-12-mcp-tools-prompt--resource)
- [3. Biến môi trường & Các kịch bản triển khai nâng cao](#3-biến-môi-trường--các-kịch-bản-triển-khai-nâng-cao)
- [4. Kiểm thử & Xử lý sự cố (Troubleshooting)](#4-kiểm-thử--xử-lý-sự-cố-troubleshooting)

---

## 1. Quy chuẩn tổ chức dữ liệu & viết tài liệu Markdown (`knowledge_base/` & `skills/`)

### 1.1. Quy chuẩn cây danh mục

Server chỉ lập chỉ mục các file `.md` nằm trong hai thư mục gốc là `knowledge_base/` (`category = knowledge_base`) và `skills/` (`category = skills`):

```text
<KB_DATA_DIR>/
├── knowledge_base/                  # Tri thức tham chiếu tĩnh (kiến trúc, quy chuẩn, đặc tả)
│   ├── architecture/                # Kiến trúc hệ thống, luồng dữ liệu, cơ chế đấu nối, vòng đời xử lý
│   ├── engines/                     # Động cơ xử lý lõi liên phân hệ (*_engine.md / *_process.md)
│   ├── modules/                     # Bản đồ nghiệp vụ theo phân hệ (khuyên dùng thêm 00_module_map.md)
│   ├── layout/                      # Đặc tả giao diện, cấu trúc form/XML/JSON UI, màn hình duyệt & báo cáo
│   ├── standards/                   # Quy ước đặt tên bảng/cột/hàm/view, chuẩn hiệu năng, lỗi thường gặp
│   └── testing/                     # Mẫu kịch bản kiểm thử (selftest), quy chuẩn bàn giao kết quả test
└── skills/                          # Quy trình thao tác chuẩn (Playbook nhiều bước cho AI Agent)
    └── <domain>/                    # Kỹ năng chuyên biệt theo hệ thống/dự án
```

**Nguyên tắc phân loại nhanh:**

| Thư mục | Bản chất nội dung | Khi nào đặt file vào đây? |
|---|---|---|
| `knowledge_base/architecture/` | **Tại sao & Tổng thể** | Sơ đồ liên kết nhiều lớp, vòng đời dữ liệu, cơ chế phân quyền/duyệt, danh mục bảng gốc. |
| `knowledge_base/engines/` | **Luồng lõi & Thuật toán** | Giải phẫu code + dữ liệu các bài toán nghiệp vụ lớn liên phân hệ. |
| `knowledge_base/modules/` | **Bản đồ nghiệp vụ** | Chi tiết từng phân hệ: cây menu chức năng, chứng từ, bảng nguồn, báo cáo. |
| `knowledge_base/layout/` | **Cấu trúc hiển thị** | Đặc tả thẻ cấu hình giao diện, control, quy tắc binding/validation. |
| `knowledge_base/standards/` | **Quy chuẩn & Bẫy lỗi** | Naming convention, tối ưu truy vấn, đóng gói nâng cấp, gotchas. |
| `knowledge_base/testing/` | **Mẫu kiểm thử** | Template self-test, checklist nghiệm thu, quy chuẩn trình bày kết quả test. |
| `skills/<domain>/` | **Làm như thế nào (How-to)** | Hướng dẫn từng bước để Agent thực thi một tác vụ cụ thể (kèm `when_to_use`). |

### 1.2. Quy tắc đặt tên file & liên kết đồ thị (GraphRAG)

1. **Mã hóa & tên file:** UTF-8 (không cần BOM), đuôi `.md`, không dấu, chữ thường; dùng `snake_case` cho `knowledge_base/` và `kebab-case` cho `skills/`.
2. **Tên file (stem) duy nhất toàn kho:** Engine phân giải tự động theo `Path(doc_id).stem`. Khi stem duy nhất, liên kết ngắn như `[[table_conventions]]` hoặc `related_to: [table_conventions]` được nối chính xác hai chiều. Nếu buộc phải trùng tên giữa hai thư mục, ghi đường dẫn tương đối đầy đủ (vd. `knowledge_base/standards/conventions.md`).
3. **Nối mạng có chủ đích:** Tài liệu `modules/` trỏ `related_to` về `architecture/`; tài liệu `skills/` khai báo `depends_on` / `related_to` tới `standards/` hoặc `architecture/`.

### 1.3. Chuẩn YAML Frontmatter & Heading tối ưu cho Search

````markdown
---
title: "Tiêu đề ngắn gọn, chứa từ khóa chính"
summary: "Tóm tắt 1-2 câu mục đích và phạm vi của tài liệu."
tags: [postgresql, standards, performance]
keywords: [từ khóa đặc thù tiếng Việt, tên bảng hoặc mã nghiệp vụ riêng]
aliases: [tu khoa khong dau, ten goi khac]
depends_on: [table_conventions]
related_to: [view_conventions]
# Bắt buộc với file trong skills/: nói KHI NÀO dùng — get_skill xếp hạng chủ yếu theo trường này.
when_to_use: "Use when <tình huống kích hoạt> (từ khóa tiếng Việt người dùng hay gõ)."
---

# Tiêu đề tài liệu

## 1. Mục tiêu & Quy tắc
Viết rõ ràng theo từng mục `##` / `###` để bộ tách chunk tạo đúng `doc_id#slug`.
Tham chiếu tới tài liệu khác bằng `[[view_conventions]]`.

```sql
-- Đặt code mẫu chuẩn trong fenced code block có gắn đúng tên ngôn ngữ (sql, xml, python, powershell...)
SELECT 1;
```
````

**Lưu ý tối ưu chỉ mục:**
- Chỉ gắn các từ khóa đặc trưng vào `keywords`/`aliases` (tránh nhồi các từ chung chung vào quá nhiều file làm loãng thứ hạng).
- Tách mục `##` / `###` hợp lý để `Heading Boost` phát huy tác dụng.
- Luôn khai báo tên ngôn ngữ sau ```` ``` ```` (`sql`, `xml`, `python`, `powershell`...) để `search_code_examples(..., lang="...")` lọc chính xác.

---

## 2. Tài liệu chi tiết 12 MCP Tools, Prompt & Resource

### Nhóm 1: Tra cứu Tri thức, Skill & Đồ thị (7 Tools)

| Tool | Tham số | Công dụng & Lưu ý sử dụng |
|---|---|---|
| `get_skill` | `task: str` | Chọn skill khớp nhất theo `when_to_use`/`name`/`title`/`keywords`, trả toàn văn skill kèm tối đa 2 ứng viên khác và các tài liệu `knowledge_base` phụ thuộc. |
| `list_catalog` | `category?: str`, `tag?: str` | Liệt kê danh mục tài liệu (`knowledge_base` hoặc `skills`) kèm `title`, `summary`, `tags`; skill có thêm `name` và `when_to_use`. |
| `search_knowledge` | `query: str`, `category?: str`, `tag?: str`, `limit: int = 5` | Tìm kiếm ở cấp độ **chunk** (hỗ trợ tiếng Việt có dấu & không dấu). Trả `chunk_id`, `heading`, `snippet`, `score` và `recommended_skill` khi phủ ≥ 60% khái niệm. |
| `get_chunk` | `chunk_id: str`, `context: int = 0` | Đọc toàn bộ nội dung section theo `chunk_id`; đặt `context=1..3` để kéo thêm đoạn liền kề trước/sau. |
| `search_code_examples` | `query: str`, `lang?: str`, `limit: int = 5` | Tìm riêng trong các fenced code block (lọc được theo `sql`, `xml`, `powershell`, `python`...). |
| `get_related` | `doc_id: str`, `max_depth: int = 2` | Duyệt đồ thị `[[wikilinks]]`, `depends_on`, `related_to` theo cả 2 chiều (chấp nhận `doc_id` đầy đủ hoặc stem ngắn). |
| `read_document` | `doc_id: str` | Đọc nguyên văn toàn bộ file Markdown (chỉ dùng khi cần ngữ cảnh trọn vẹn cả file). |

**Prompt & Resource:**
- Prompt `apply_skill(task)`: trong Claude Code gõ `/mcp__team-brain-mcp__apply_skill <mô tả việc>` để nạp skill khớp nhất vào hội thoại.
- Resource `skill://{name}` và `teambrain://skills`: gắn bằng `@` trong client hỗ trợ MCP Resources.

### Nhóm 2: Layout Tools (5 Tools — chuyên dụng BRAVO 10R2)

Các hàm thuần xử lý văn bản/JSON (không kết nối DB, không ghi file):

| Tool | Tham số | Công dụng & Lưu ý sử dụng |
|---|---|---|
| `layout_decode` | `layoutdata: str`, `pretty: bool = True` | Giải nén `b00layoutdata` (base64 hoặc `\x` hex) ra XML dễ đọc (thụt tab, LF, không BOM, giữ `"`), trả thêm `zip_entry`, `zip_md5`. |
| `layout_encode` | `xml: str` | Nén XML đúng định dạng live (minify giữ comment & giá trị khoảng trắng, UTF-8 không BOM, ZIP 1 entry `Xml`), tự kiểm tra round-trip. |
| `layout_lint` | `xml: str`, `datasource_xml?: str` | Kiểm tra lỗi (XML hỏng, thẻ con trùng tên) và cảnh báo (thiếu ngôn ngữ, 2 comment liền nhau, `&quot;`, `\r\r\n`, BOM, `<Execute>` thiếu evaluator). |
| `gen_registration_sql` | `command_key`, `screen_type`, `texts`, `user_id`, `layouts[]`, ... | Sinh 4 file UP/REVERT idempotent khai báo chức năng mới (`b00command`, `b00module1`, `b00layout`, `b00layoutdata`). |
| `find_layout_examples` | `query`, `kind?`, `command_filter?`, `regex=False`, `limit=5`, `context=300` | Tìm mẫu XML thật trong `layouts_xml/` theo `kind`: `datasource`, `form`, `report`, `explorer`, `mainwindow`, `wizard`, `dashboard`, `mobile`, `portal`. |

---

## 3. Biến môi trường & Các kịch bản triển khai nâng cao

### 3.1. Bảng biến môi trường đầy đủ

| Biến môi trường | Mặc định | Mô tả |
|---|---|---|
| `KB_DATA_DIR` | Thư mục gốc hoặc `CWD` | Đường dẫn chứa `knowledge_base/` và `skills/` (hỗ trợ cả đường dẫn local lẫn UNC LAN như `\\server\Share\team-brain`). |
| `KB_DB_PATH` | `<KB_DATA_DIR>/.cache/team_brain.db` | Đường dẫn file SQLite vật lý. Đặt `:memory:` nếu chỉ muốn chạy trên RAM. |
| `KB_REPO_URL` | `""` *(tắt)* | URL kho Git private nội bộ chứa KB + Skills (chỉ dùng khi không đặt `KB_DATA_DIR`). |
| `KB_CACHE_DIR` | `~/.cache/team-brain-mcp` | Thư mục clone cache khi dùng chế độ `KB_REPO_URL`. |
| `KB_SYNC_COOLDOWN` | `5` | Thời gian tối thiểu (giây) giữa 2 lần tính lại hash MD5 thư mục. |
| `KB_SYNC_INTERVAL` | `15` | Chu kỳ (giây) của luồng đồng bộ ngầm tự cập nhật DB (`0` để tắt). |
| `MCP_TRANSPORT` | `stdio` | Giao thức mặc định (`stdio` hoặc `streamable-http`). |
| `MCP_HOST` | `127.0.0.1` | Địa chỉ bind khi chạy `streamable-http` (`0.0.0.0` khi dùng `--lan`). |
| `MCP_PORT` | `8765` | Cổng HTTP khi chạy `streamable-http`. |
| `LAYOUTS_XML_DIR` | `<KB_DATA_DIR>/layouts_xml` | Thư mục bản xuất layout cho `find_layout_examples`. |
| `KB_USAGE_LOG` | `<thư mục DB>/usage_log.jsonl` | Nhật ký gọi tool (đặt `0` để tắt; không ghi nội dung tài liệu). |

### 3.2. Các kịch bản cấu hình JSON nâng cao

- **Chạy nhiều "bộ não" song song cho nhiều dự án:**
  ```json
  {
    "mcpServers": {
      "brain-du-an-a": {
        "command": "uvx",
        "args": ["--from", "git+https://github.com/lamsaoco/simple_mcp_server.git", "team-brain-mcp", "--data-dir", "D:/KB_DuAnA"]
      },
      "brain-du-an-b": {
        "command": "uvx",
        "args": ["--from", "git+https://github.com/lamsaoco/simple_mcp_server.git", "team-brain-mcp", "--data-dir", "D:/KB_DuAnB"]
      }
    }
  }
  ```
- **Đồng bộ tự động từ kho Git Private chứa KB + Skills (`KB_REPO_URL`):**
  ```json
  {
    "mcpServers": {
      "team-brain-mcp": {
        "command": "uvx",
        "args": ["--from", "git+https://github.com/lamsaoco/simple_mcp_server.git", "team-brain-mcp"],
        "env": {
          "KB_REPO_URL": "https://github.com/<org>/my-private-kb.git",
          "KB_SYNC_COOLDOWN": "60"
        }
      }
    }
  }
  ```
- **Chạy từ thư mục đã clone trên máy (Developer):**
  ```json
  {
    "mcpServers": {
      "team-brain-mcp": {
        "command": "uv",
        "args": ["--directory", "D:/Workspaces/team-brain-mcp", "run", "team-brain-mcp", "--data-dir", "D:/TeamBrainData"]
      }
    }
  }
  ```

---

## 4. Kiểm thử & Xử lý sự cố (Troubleshooting)

### Chạy bộ kiểm thử
```powershell
uv run pytest -v
```
- `tests/test_cli.py`: Lệnh `init`, cờ `--lan`, `_detect_lan_ip()` và CWD fallback.
- `tests/test_indexer.py`: `normalize_vi`, tách chunk + context, escape FTS5, Code Search, GraphRAG chống chu trình, `DataSyncer` cooldown, và Persistent SQLite WAL.
- `tests/test_skill_routing.py`: `when_to_use`, `find_skills`/`get_skill`, `recommended_skill`, prompt/resource, usage log và nâng cấp DB schema v4 → v5.
- `tests/test_layout_tools.py`: 5 Layout Tools và kiểm tra đăng ký trên server.

### Xử lý sự cố nhanh
- **Đã sửa file `.md` nhưng search chưa thấy:** Background sync chạy mỗi `15s` (cooldown `5s`). Có thể đặt `KB_SYNC_COOLDOWN=1` và `KB_SYNC_INTERVAL=5` khi biên tập liên tục.
- **Lỗi `ModuleNotFoundError: No module named 'mcp.server.fastmcp'`:** Server hỗ trợ cả `mcp 2.x` (`MCPServer`) lẫn fallback `mcp 1.x` (`FastMCP`); hãy chạy qua `uvx` hoặc `uv run`.
- **Lỗi HTTP `400 Direct IP access is not allowed` trong mạng công ty:** Do proxy chặn IP nội bộ. Thêm dải IP LAN vào `NO_PROXY=127.0.0.1,localhost,192.168.0.0/16,10.0.0.0/8`.
