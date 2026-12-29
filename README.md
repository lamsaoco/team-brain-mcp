<p align="center">
  <img src="docs/assets/hero_banner.png" alt="team-brain-mcp" width="100%">
</p>

<p align="center">
  <a href="https://github.com/lamsaoco/team-brain-mcp/actions/workflows/ci.yml"><img src="https://github.com/lamsaoco/team-brain-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/version-0.11.1-6366f1" alt="Version 0.11.1">
  <img src="https://img.shields.io/badge/python-3.10%2B-06b6d4" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/transport-stdio%20%7C%20LAN%20HTTP-059669" alt="stdio and LAN HTTP">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#prompt-cho-ai-agent">Prompt AI</a> ·
  <a href="#cài-đặt">Cài đặt</a> ·
  <a href="#thống-kê-sử-dụng-dashboard">Dashboard</a> ·
  <a href="#tài-liệu">Tài liệu</a> ·
  <a href="#an-toàn">An toàn</a>
</p>

## Điểm nổi bật

| | |
|---|---|
| ⚡ **Tìm kiếm tiếng Việt siêu tốc** | Chỉ mục **SQLite FTS5 WAL** + bỏ dấu + từ đồng nghĩa (`synonyms.yaml`), không cần Vector DB hay API key. |
| 🕸️ **GraphRAG nhẹ & Tiết kiệm token** | Cắt nhỏ theo heading (`get_chunk`), duyệt liên kết 2 chiều `[[wikilink]]` (`get_related`), tách riêng tủ code mẫu. |
| 🎯 **Điều phối Skill tự động** | AI tự chọn đúng quy trình của team (`get_skill` theo `when_to_use`) thay vì làm theo thói quen chung. |
| 🚀 **Cài 1 lệnh cho 6 ứng dụng AI** | `uvx ... install` tự thêm vào **Claude Code, Antigravity, Cursor, VS Code, Claude Desktop, Codex** (dùng được cả offline). |
| 👥 **Dùng chung LAN & Duyệt đề xuất** | Bật `--lan` chia sẻ cả phòng ban qua 1 link HTTP; ai cũng gửi được đề xuất (`propose_knowledge`), quản trị duyệt (`review_knowledge`). |
| 📊 **Dashboard `/stats` tích hợp sẵn** | Giao diện Sáng/Tối hiện đại, 0 thư viện ngoài: xem câu hỏi trắng tay, top tài liệu nóng, skill hay dùng và tài liệu quá hạn. |

## Prompt cho AI Agent

Chép đoạn phù hợp, dán vào ứng dụng AI. AI làm hết phần cài đặt.

**Tôi nhận được file kho** (AI sẽ hỏi bạn để file ở đâu):

```text
Cài MCP team-brain-mcp cho tôi:
1. Hỏi tôi đang để file kho team-brain-kb_*.zip ở đâu và chờ tôi trả lời, đừng tự đoán thư mục.
2. Chưa có lệnh `uvx` thì cài uv: https://docs.astral.sh/uv/getting-started/installation/
3. Chạy, thay phần trong ngoặc kép bằng đường dẫn tôi đưa: uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<đường dẫn đầy đủ tới file zip>"
4. Cho tôi xem kết quả, rồi nhắc tôi thoát hẳn và mở lại ứng dụng AI.
```

**Tôi nhận được link:** mở link bằng trình duyệt, trang hiện ra có sẵn prompt với đúng địa chỉ.

**Tôi chưa có kho, muốn lập mới:**

```text
Lập kho tri thức mới ở "<ĐƯỜNG DẪN, ví dụ D:/MyTeamBrain>" bằng MCP team-brain-mcp:
1. Chưa có lệnh `uvx` thì cài uv: https://docs.astral.sh/uv/getting-started/installation/
2. Chạy: uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp init "<ĐƯỜNG DẪN>"
3. Thêm đoạn JSON lệnh in ra vào cấu hình MCP của ứng dụng AI này. Sao lưu file trước khi sửa, giữ nguyên các MCP khác.
4. Nhắc tôi mở lại ứng dụng, rồi gọi thử `list_catalog` để xác nhận.
```

**Tôi là người quản trị:** [mở kho qua LAN](docs/server_setup.md) · [đóng gói, duyệt đề xuất](docs/admin_guide.md)

## Cài đặt

| Bạn có | Cách làm |
|---|---|
| **Link** của công ty | Mở bằng trình duyệt rồi bấm vào ứng dụng AI của bạn. Không phải cài gì |
| **File kho** `.zip` | Chạy lệnh dưới với đường dẫn tới file, mở lại ứng dụng AI |

```powershell
uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<đường dẫn file zip>"
```

Máy cần có [uv](https://docs.astral.sh/uv/getting-started/installation/). Lệnh tự cài kho và tự thêm vào các ứng dụng AI trên máy. Chương trình tự cập nhật từ GitHub; chỉ khi có file kho mới mới cần chạy lại lệnh này. Chi tiết và cách gỡ lỗi: [Cài đặt](docs/client_setup.md).

## Dùng hằng ngày

Cứ hỏi như bình thường, AI tự tra kho:

- "Công nợ quá hạn tính thế nào? Cho biết tên tài liệu."
- "Viết báo cáo tồn kho theo kho, làm theo skill của team."
- "Vừa tìm ra nguyên nhân lỗi này, gửi đề xuất bổ sung vào kho giúp tôi."

Thêm câu mẫu và mẹo: [Dùng kho hằng ngày](docs/user_guide.md).

## Thống kê sử dụng (Dashboard)

Biết rõ tài liệu/skill nào hay được tra cứu nhất và câu hỏi nào đang trượt kết quả để ưu tiên bảo trì:

<p align="center">
  <a href="docs/assets/dashboard_preview.png"><img src="docs/assets/dashboard_preview.png" alt="Dashboard thống kê sử dụng team-brain-mcp" width="720"></a><br>
  <sub>Giao diện Tối khi mở trên máy cá nhân, số liệu minh họa. Mở qua LAN thì có thêm nút “Hướng dẫn cài”. Bấm vào ảnh để xem cỡ lớn.</sub>
</p>

- **Khi mở kho qua LAN (`--lan`):** mở trực tiếp `http://<địa-chỉ-máy>:8765/stats` (hoặc `/stats.json`) trên trình duyệt.
- **Khi chạy trên máy cá nhân (`stdio`):**
  ```powershell
  uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp stats --data-dir "<ĐƯỜNG_DẪN_KHO>" --open
  ```
  *(Trong thư mục mã nguồn: `uv run --directory team-brain-mcp team-brain-mcp stats --open`.)*
- Hỗ trợ chuyển kỳ **`7 ngày` / `30 ngày` / `Tất cả`**, nút **`Tải JSON`**, 17 phong cách (**Tối giản** mặc định; theo cá tính như Trầm lặng, Nghệ thuật, Công nghệ, Năng động; theo chủ đề anime/manga và bóng đá) và chế độ **Tự động / Sáng / Tối** ngay trên trang, chạy hoàn toàn offline. Tùy chọn CLI: `--days <số ngày>` (`0` = tất cả), `--json`, `--open`.
- Số liệu lấy từ nhật ký trên máy chạy kho: thời điểm, công cụ, **câu tra cứu**, tài liệu đã mở. Không ghi ai hỏi, không ghi hội thoại với AI. Đặt `KB_USAGE_LOG=0` để tắt nhật ký.

## Tài liệu

| Bạn là | Đọc |
|---|---|
| **Đồng nghiệp** | [Cài đặt](docs/client_setup.md) → [Dùng kho hằng ngày](docs/user_guide.md) |
| **Người quản trị** | [Mở kho qua LAN](docs/server_setup.md) · [Quản trị kho](docs/admin_guide.md) |
| **Người viết tài liệu** | [Viết tài liệu cho kho](docs/authoring_guide.md) |
| **Lập trình viên** | [Tra cứu lệnh, công cụ, biến môi trường](docs/reference.md) · [Bên trong chương trình](docs/architecture.md) |

## Cách hoạt động

```text
Bạn hỏi → ứng dụng AI → team-brain-mcp → kho tài liệu (trên máy bạn hoặc máy LAN)
                              ├─ get_skill            chọn quy trình phù hợp
                              ├─ search_knowledge     tìm đúng mục, trả về đoạn ngắn
                              └─ propose_knowledge    gửi đề xuất, chờ người quản trị duyệt
```

Kho là một thư mục file Markdown. Sửa file là có hiệu lực sau khoảng 15 giây.

```text
<KHO>/
├── knowledge_base/     tài liệu tra cứu
├── skills/             quy trình từng bước
├── INSTRUCTIONS.md     luật chung cho AI (tùy chọn)
└── synonyms.yaml       từ viết tắt, từ đồng nghĩa của team (tùy chọn)
```

| Nhóm công cụ | Gồm |
|---|---|
| Tra cứu (6) | `get_skill`, `list_catalog`, `search_knowledge` (tìm cả code mẫu), `get_chunk`, `get_related`, `read_document` |
| Đề xuất (2, thêm 1 cho quản trị) | `propose_knowledge`, `my_knowledge_requests`, `review_knowledge` |
| Layout BRAVO 10R2 (4, xử lý layout vừa đọc từ DB qua MCP `postgres`) | `layout_decode`, `layout_encode`, `layout_lint`, `gen_registration_sql` |

## An toàn

- GitHub chỉ có chương trình. **Kho tri thức không nằm trên GitHub**, nó ở máy của bạn.
- Đoạn tài liệu AI đọc sẽ được gửi tới hãng AI bạn dùng: chỉ dùng tài khoản công ty cho phép.
- Link LAN không có đăng nhập: chỉ mở trong mạng công ty hoặc VPN. Ai có link cũng xem được `/stats`, gồm cả câu tra cứu và việc người dùng đã hỏi.
- Người dùng chỉ đọc và đề xuất, chỉ người quản trị sửa được kho.

## Giấy phép

[MIT](LICENSE)
