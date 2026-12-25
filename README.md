# `team-brain-mcp`

**On-Premise Team Knowledge Base & Skills MCP Server** — máy chủ **Model Context Protocol (MCP)** chạy hoàn toàn nội bộ (**chi phí = 0**, không cần Vector DB hay API key), kết hợp **Chunked SQLite FTS5 + tìm kiếm tiếng Việt không dấu + Code Examples Search + GraphRAG + Skill Routing (`get_skill`)**.

> **Tóm tắt cho người mới:** `team-brain-mcp` giống như một **"thư viện số cá nhân"** cho AI. Bạn **không cần tải mã nguồn**, **không cần cài Python thủ công**, và **không cần chạy file `.ps1`/`.bat`**. Phần mềm (khung engine) và dữ liệu (`knowledge_base/` + `skills/`) tách rời hoàn toàn nên đổi bộ tài liệu chỉ mất 5 giây.

---

## Tính năng nổi bật

- **Cài 1 dòng bằng `uvx`, chạy đa nền tảng** (Windows / macOS / Linux), tự đồng bộ ngầm mỗi `15s` vào **SQLite WAL** (`.cache/team_brain.db`).
- **Tìm kiếm tối ưu tiếng Việt & Code mẫu:** Bỏ dấu (`normalize_vi`), từ đồng nghĩa kỹ thuật, cắt chunk theo `##`/`###` (`get_chunk`), tách riêng tủ code mẫu (`search_code_examples`).
- **GraphRAG nhẹ & Điều phối Skill:** Duyệt liên kết `[[wikilink]]` 2 chiều (`get_related`) và tự chọn đúng quy trình làm việc (`get_skill` theo `when_to_use`).
- **Chia sẻ cả phòng ban bằng 1 lệnh (`--lan`):** Máy đồng nghiệp không cần cài `uv` hay Python, chỉ dán 1 link HTTP nội bộ.
- **Tách sạch dữ liệu nội bộ:** Hỗ trợ trỏ thư mục local, ổ mạng LAN (`\\server\...`) hoặc Git private (`KB_REPO_URL`).

---

## Tại sao nên dùng `team-brain-mcp`? (So sánh 3 phương án)

| Tiêu chí | 1. Không có kho tri thức (bảo thẳng AI tự làm) | 2. Có kho tri thức dạng file `.md` thường (`read_file` / `grep`) | 3. Dùng `team-brain-mcp` |
|---|---|---|---|
| **Độ chính xác theo quy chuẩn nội bộ** | **Dễ bịa / sai quy ước team.** AI chỉ đoán theo kiến thức chung hoặc phải dò lặp lại code/DB từ đầu ở mỗi phiên chat mới. | **Có tài liệu**, nhưng AI phải tự đoán tên file cần mở, dễ bỏ sót tài liệu liên quan ở thư mục khác. | **Chuẩn & có liên kết.** Tự động tìm đúng tài liệu, nối mạng 2 chiều qua `get_related` (`[[wikilink]]`) và ép đúng quy trình qua `get_skill`. |
| **Token & Context Window** | **Rất tốn.** Phải giải thích lại bối cảnh dài dòng hoặc để AI đọc hàng loạt file/bảng thô ở mỗi cuộc hội thoại. | **Dễ phình context.** Mở nguyên file `.md` dài hàng trăm–nghìn dòng gây loãng chú ý (*lost-in-the-middle*). | **Tiết kiệm tối đa.** Chỉ trả đúng `chunk` + `snippet` sát nhất; cần xem rộng hơn mới gọi `get_chunk(..., context=1..3)`. |
| **Tốc độ & Tìm kiếm tiếng Việt** | **Chậm (nhiều vòng lặp dò đoán)** và mất trí nhớ sau mỗi phiên chat. | **Kém linh hoạt.** `grep` dễ trượt khi gõ tiếng Việt thiếu dấu, đảo từ hoặc dùng từ đồng nghĩa. | **Tức thì (vài ms)** trên chỉ mục SQLite FTS5 `WAL`, chuẩn hóa tiếng Việt không dấu (`normalize_vi`) + từ đồng nghĩa kỹ thuật. |
| **Tra cứu Code mẫu & Đồng bộ cả team** | Không tích lũy được kinh nghiệm/code chuẩn cho đồng nghiệp. | Mỗi người phải tự copy/clone file về máy, tự đọc lướt để tách code mẫu. | **Tách riêng tủ code mẫu** (`search_code_examples`), tự cập nhật sau `15s`, chia sẻ cả phòng ban bằng 1 lệnh `--lan`. |

> Xem phân tích kỹ thuật chi tiết và mô hình kết hợp `team-brain-mcp` với MCP Database tại **[docs/architecture.md](docs/architecture.md#4-so-sánh-hiệu-quả-tối-ưu-team-brain-mcp-vs-đọc-md-thường-vs-dùng-thẳng-mcp-postgresql)**.

---

## Cài đặt nhanh (Chọn 1 trong 2 cách)

### Cách 1: Copy Prompt cho AI Agent làm hộ từ A–Z (Khuyên dùng cho người không chuyên)

Bấm nút **Copy** và dán thẳng vào cửa sổ chat của **Antigravity / Claude Code / Cursor**:

#### Prompt 1 — Cài đặt mới từ đầu (Không cần Git — AI tự cài `uv`, tạo kho tri thức & gắn vào ứng dụng AI)
```text
Hãy cài đặt MCP server `team-brain-mcp` giúp tôi (KHÔNG cần cài Git, chỉ dùng `uvx` tải trực tiếp file ZIP):
1. Kiểm tra `uvx --version`. Nếu chưa có `uv`, cài `uv` phù hợp hệ điều hành rồi dùng đúng đường dẫn `uvx`.
2. Dùng thư mục kho tri thức: "<ĐIỀN_ĐƯỜNG_DẪN, ví dụ D:/MyTeamBrain>". Nếu chưa có `knowledge_base/` hoặc `skills/`, chạy:
   `uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp init "<ĐƯỜNG_DẪN>"`
3. Tìm file cấu hình MCP của ứng dụng AI này (Antigravity: `~/.gemini/config/mcp_config.json`; Claude Code: `~/.claude.json`; Cursor: `~/.cursor/mcp.json`), sao lưu rồi thêm đúng block sau vào `"mcpServers"` (giữ nguyên các MCP khác):
   `"team-brain-mcp": { "command": "uvx", "args": ["--from", "https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip", "team-brain-mcp", "--data-dir", "<ĐƯỜNG_DẪN>"] }`
4. Chạy thử `uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp --help` để xác nhận chạy OK, rồi hướng dẫn ngắn gọn bằng tiếng Việt cách Reload MCP.
```

#### Prompt 2 — Đổi sang kho `knowledge_base/` & `skills/` khác (hoặc chạy song song nhiều kho)
```text
Hãy cập nhật cấu hình MCP `team-brain-mcp` giúp tôi:
- [Chọn 1 trong 2]:
  (A) Đổi `--data-dir` của `team-brain-mcp` sang thư mục mới: "<ĐƯỜNG_DẪN_MỚI>".
  (B) Giữ nguyên `team-brain-mcp` cũ và thêm MCP mới tên `"team-brain-<TÊN_DỰ_ÁN>"` trỏ tới "<ĐƯỜNG_DẪN_MỚI>" (hoặc `KB_REPO_URL` = "<URL_GIT_KB_RIÊNG>").
- Kiểm tra thư mục mới đã có `knowledge_base/` & `skills/` hợp lệ, giữ nguyên các MCP khác và hướng dẫn tôi cách Reload.
```

#### Prompt 3 — Bật máy chủ dùng chung cho cả phòng ban qua mạng LAN (`--lan`)
```text
Hãy chạy `team-brain-mcp` ở chế độ máy chủ LAN bằng lệnh:
`uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp --lan --port 8765 --data-dir "<ĐƯỜNG_DẪN_THƯ_MỤC_KB>"`
Sau đó gửi lại cho tôi đúng đoạn JSON chứa IP LAN để gửi cho đồng nghiệp dán vào ứng dụng AI (không cần cài gì trên máy đồng nghiệp).
```

#### Prompt 4 — Mẫu câu chat sử dụng hằng ngày (HDSD nhanh)
```text
# Xem danh mục tài liệu & skill hiện có:
"Hãy dùng team-brain-mcp liệt kê toàn bộ tài liệu và skill hiện có, tóm tắt ngắn gọn cho tôi."

# Tra cứu trước khi trả lời (không tự bịa):
"Trước khi trả lời, hãy tra cứu trong team-brain-mcp về chủ đề <TÊN_CHỦ_ĐỀ> và trích dẫn nguồn tài liệu."

# Áp đúng quy trình (Skill) của team:
"Hãy gọi get_skill trong team-brain-mcp để áp dụng đúng quy trình của team cho việc: <MÔ_TẢ_CÔNG_VIỆC>."

# Nhờ AI tự viết tài liệu mới nạp vào kho tri thức:
"Hãy tóm tắt nội dung trên thành 1 file Markdown chuẩn YAML frontmatter (title, summary, tags, keywords, related_to) và lưu vào đúng thư mục con trong knowledge_base/ của team-brain-mcp."
```

> Xem thêm Prompt tự phân loại & chuẩn hóa dữ liệu kho tri thức tại **[docs/prompts.md](docs/prompts.md)**.

---

### Cách 2: Tự cài thủ công trong 2 bước

#### Bước 1 — Cài `uv` (chỉ làm 1 lần trên máy) & chuẩn bị thư mục dữ liệu
- **Cài `uv`:**
  - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
  - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Tạo thư mục kho tri thức mẫu** *(không cần Git; nếu đồng nghiệp đã gửi sẵn `knowledge_base/` & `skills/`, chỉ cần giải nén ra `D:\MyTeamBrain` rồi bỏ qua lệnh này)*:
  ```powershell
  uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp init "D:\MyTeamBrain"
  ```

#### Bước 2 — Dán cấu hình vào ứng dụng AI (Antigravity / Claude Code / Cursor / VS Code)
```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "uvx",
      "args": [
        "--from",
        "https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip",
        "team-brain-mcp",
        "--data-dir",
        "D:/MyTeamBrain"
      ]
    }
  }
}
```
Lưu file và **Reload MCP** (hoặc khởi động lại ứng dụng AI). Khi bạn thêm/sửa file `.md` trong `D:\MyTeamBrain\knowledge_base\` hoặc `skills\`, server tự cập nhật sau `15s`.

> **Máy hay mất mạng:** `uvx` hỏi GitHub mỗi lần mở, không vào được thì MCP báo lỗi. Sau lần chạy đầu, thêm `"--offline",` ngay trước `"--from"`. Khi muốn lên bản mới, chạy một lần `uvx --refresh --from <link ở trên> team-brain-mcp --help`.

---

## Đổi Kho tri thức nhanh & Chia sẻ phòng ban (`--lan`)

- **Đổi sang bộ `knowledge_base/` & `skills/` khác:** Chỉ cần sửa đúng dòng `"D:/MyTeamBrain"` ở cấu hình trên sang thư mục mới (hoặc chạy nhiều kho song song / đồng bộ từ Git private `KB_REPO_URL` — xem [docs/authoring_guide.md](docs/authoring_guide.md#42-các-kịch-bản-cấu-hình-json-nâng-cao)).
- **Tùy biến riêng cho từng team không cần sửa code:** Đặt file `INSTRUCTIONS.md` (luật nạp vào system prompt của AI) và `synonyms.yaml` (từ đồng nghĩa / từ viết tắt nội bộ) ngay trong thư mục dữ liệu — xem hướng dẫn chi tiết tại **[docs/authoring_guide.md](docs/authoring_guide.md#2-tùy-biến-hành-vi-ai-bằng-instructionsmd--từ-đồng-nghĩa-synonymsyaml)**.
- **Chia sẻ 1 kho cho cả phòng ban (máy đồng nghiệp không cần cài gì):**
  ```powershell
  uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp --lan --data-dir "D:\MyTeamBrain"
  ```
  Server tự dò IP LAN và in sẵn đoạn JSON (`http://<IP>:8765/mcp`) để gửi cho đồng nghiệp dán vào ứng dụng AI.
  Chạy lâu dài trên máy chủ riêng (tự khởi động, mở cổng, sao lưu): **[docs/server_setup.md](docs/server_setup.md)**.
- **Đồng nghiệp nối vào (dán link, hoặc cài trên máy để dùng cả khi mất mạng công ty), kèm prompt cho AI Agent:** **[docs/client_setup.md](docs/client_setup.md)**. Kho cho cách cài trên máy là một file zip do người quản trị đóng gói (`pack`) và tự gửi; máy chủ không cho tải kho.

---

## Thu thập kinh nghiệm & Đề xuất sửa kho gốc

| Cách chạy | Người dùng | Người quản trị |
|---|---|---|
| **Riêng từng máy** | Kinh nghiệm lưu trên máy mình. Nói "xuất file kinh nghiệm" để lấy file `KINH_NGHIEM_<người>_<máy>.md` rồi gửi đi; AI nhắc sau 7 ngày nếu chưa gửi. | Nói "gộp file kinh nghiệm ở <thư mục>", xem từng mục rồi quyết định. |
| **Cài trên máy từ file kho (`install`)** | Lưu trên máy, tự gửi vào hàng chờ khi vào được máy chủ; tự nhận kết quả duyệt. | Nói "duyệt đề xuất". |
| **LAN (`--lan`)** | Đề xuất vào thẳng hàng chờ trên máy chủ; hỏi lại được kết quả và lý do. | Nói "duyệt đề xuất". |

Người quản trị thêm `--admin` vào cấu hình MCP **trên máy mình** và trỏ `--data-dir` tới kho gốc. Máy chủ LAN không có đăng nhập nên không bao giờ mở công cụ duyệt, kể cả khi bật `--admin`; tên người gửi là do họ tự khai.

---

## Tham số CLI & Công cụ MCP chính

```text
team-brain-mcp init [DIR]                     # Tạo khung knowledge_base/ + skills/ mẫu & in JSON
team-brain-mcp [--data-dir DIR] [--lan] [--port 8765] [--transport stdio|streamable-http] [--admin]
team-brain-mcp pack --data-dir DIR [--send-to http://<SERVER>:8765] [--no-layouts]   # Quản trị: đóng gói kho thành 1 file zip
team-brain-mcp install FILE.zip               # Đồng nghiệp: cài hoặc cập nhật kho từ file đó & in JSON
```

| Nhóm | Công cụ MCP | Vai trò tóm tắt |
|---|---|---|
| **Tri thức & Skill (7)** | `get_skill`, `list_catalog`, `search_knowledge`, `get_chunk`, `search_code_examples`, `get_related`, `read_document` | Chọn quy trình skill, tìm kiếm theo chunk, tìm code mẫu theo ngôn ngữ, duyệt đồ thị `[[wikilink]]`. |
| **Đề xuất sửa kho (2 + 1)** | `propose_knowledge`, `my_knowledge_requests`; `review_knowledge` (chỉ quản trị) | Ai cũng gửi được đề xuất, chỉ người quản trị gộp vào kho gốc. |
| **Layout Tools (5 — tùy chọn)** | `layout_decode`, `layout_encode`, `layout_lint`, `gen_registration_sql`, `find_layout_examples` | Tự động bật khi có `layouts_xml/` (hoặc `--enable-layout-tools`); team khác mặc định chỉ thấy 7 tool lõi gọn sạch. |

Chi tiết từng tham số, biến môi trường, Prompt `apply_skill` & Resource `skill://{name}` xem tại **[docs/authoring_guide.md](docs/authoring_guide.md#3-tài-liệu-chi-tiết-12-mcp-tools-prompt--resource)**.

---

## Dành cho Developer

```powershell
git clone https://github.com/lamsaoco/team-brain-mcp.git
cd team-brain-mcp
uv sync --extra dev
uv run pytest -v
```

```text
team-brain-mcp/
├── LICENSE                    # MIT License
├── .github/workflows/ci.yml   # GitHub Actions CI tự chạy pytest khi push/PR
├── pyproject.toml / uv.lock   # Đóng gói hatchling & khóa dependencies
├── src/team_brain_mcp/        # sync.py, indexer.py, contrib.py, outbox.py, package.py, layout_tools.py, server.py
├── docs/                      # Tài liệu chuyên sâu (prompts, architecture, authoring_guide)
├── tests/                     # test_cli.py, test_indexer.py, test_skill_routing.py, test_contrib.py, test_outbox.py, test_package.py, test_layout_tools.py
└── knowledge_base/, skills/, INSTRUCTIONS.md, synonyms.yaml  # (Ignored trên Git) Dữ liệu riêng của từng team
```

---

## Tài liệu chuyên sâu (`docs/`)

| Tài liệu | Nội dung |
|---|---|
| **[docs/prompts.md](docs/prompts.md)** | Trọn bộ **5 Prompt chuẩn** copy-paste cho AI Agent: cài mới A–Z, đổi kho KB/chạy song song, bật máy chủ LAN, câu chat HDSD hằng ngày, và tự nạp tài liệu chuẩn hóa. |
| **[docs/architecture.md](docs/architecture.md)** | Cấu trúc **SQLite WAL**, giải thích luồng hoạt động & tối ưu `indexer.py` / `server.py` (cả bản trực quan lẫn bản kỹ sư), và **so sánh `team-brain-mcp` vs. đọc `.md` thường vs. dùng thẳng MCP PostgreSQL**. |
| **[docs/authoring_guide.md](docs/authoring_guide.md)** | Quy chuẩn viết `knowledge_base/` & `skills/`, hướng dẫn tùy biến **`INSTRUCTIONS.md` & `synonyms.yaml`**, tài liệu 12 MCP Tools, biến môi trường & Troubleshooting. |
