# team-brain-mcp

Kho tri thức và quy trình làm việc của team, gắn thẳng vào ứng dụng AI: Claude Code, Antigravity, Cursor, VS Code (Copilot), Claude Desktop, Codex.

## Mục đích và lợi ích

AI không biết nghiệp vụ và quy ước nội bộ nên hay đoán. MCP này cho AI tra kho của team trước khi trả lời.

- **Đúng theo tài liệu của team**, có tên tài liệu để kiểm lại.
- **Làm theo quy trình có sẵn (skill)** cho những việc hay lặp lại.
- **Đỡ tốn token:** chỉ đọc đúng mục cần. Gõ tiếng Việt không dấu vẫn tìm ra.
- **Giữ lại kinh nghiệm:** ai cũng gửi được đề xuất, người quản trị duyệt rồi gộp vào kho.
- **Gọn:** chạy trên máy của bạn, không cần tài khoản, API key hay phí.

## Prompt cho AI Agent

Chép đoạn phù hợp, dán vào ứng dụng AI. AI làm hết phần cài đặt.

**Tôi nhận được file kho** (lưu file vào Downloads trước):

```text
Cài MCP team-brain-mcp cho tôi, file kho đã nằm trong Downloads:
1. Chưa có lệnh `uvx` thì cài uv: https://docs.astral.sh/uv/getting-started/installation/
2. Chạy: uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install
3. Cho tôi xem kết quả, rồi nhắc tôi thoát hẳn và mở lại ứng dụng AI.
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
| **File kho** `.zip` | Lưu vào Downloads, chạy lệnh dưới, mở lại ứng dụng AI |

```powershell
uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install
```

Máy cần có [uv](https://docs.astral.sh/uv/getting-started/installation/). Lệnh tự cài kho và tự thêm vào các ứng dụng AI trên máy. Có file kho mới thì chạy lại đúng lệnh này. Chi tiết và cách gỡ lỗi: [Cài đặt](docs/client_setup.md).

## Dùng hằng ngày

Cứ hỏi như bình thường, AI tự tra kho:

- "Công nợ quá hạn tính thế nào? Cho biết tên tài liệu."
- "Viết báo cáo tồn kho theo kho, làm theo skill của team."
- "Vừa tìm ra nguyên nhân lỗi này, gửi đề xuất bổ sung vào kho giúp tôi."

Thêm câu mẫu và mẹo: [Dùng kho hằng ngày](docs/user_guide.md).

## Thống kê sử dụng (Dashboard)

Biết rõ tài liệu/skill nào hay được tra cứu nhất và câu hỏi nào đang trượt kết quả để ưu tiên bảo trì:

![Dashboard thống kê sử dụng team-brain-mcp](docs/assets/dashboard_preview.png)

- **Khi mở kho qua LAN (`--lan`):** mở trực tiếp `http://<địa-chỉ-máy>:8765/stats` (hoặc `/stats.json`) trên trình duyệt.
- **Khi chạy trên máy cá nhân (`stdio`):**
  ```powershell
  uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp stats --data-dir "<ĐƯỜNG_DẪN_KHO>" --open
  ```
  *(Trong thư mục mã nguồn: `uv run --directory team-brain-mcp team-brain-mcp stats --open`.)*
- Hỗ trợ chuyển kỳ **`7 ngày` / `30 ngày` / `Tất cả`**, nút **`Tải JSON`** và đổi giao diện **Sáng / Tối** ngay trên trang (chạy hoàn toàn offline, không lưu nội dung hội thoại hay dữ liệu nhạy cảm). Tùy chọn CLI: `--days <số ngày>` (`0` = tất cả), `--json`, `--open`.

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
| Tra cứu (7) | `get_skill`, `list_catalog`, `search_knowledge`, `get_chunk`, `search_code_examples`, `get_related`, `read_document` |
| Đề xuất (2, thêm 1 cho quản trị) | `propose_knowledge`, `my_knowledge_requests`, `review_knowledge` |
| Layout BRAVO 10R2 (5, chỉ khi kho có `layouts_xml/`) | `layout_decode`, `layout_encode`, `layout_lint`, `gen_registration_sql`, `find_layout_examples` |

## An toàn

- GitHub chỉ có chương trình. **Kho tri thức không nằm trên GitHub**, nó ở máy của bạn.
- Đoạn tài liệu AI đọc sẽ được gửi tới hãng AI bạn dùng: chỉ dùng tài khoản công ty cho phép.
- Link LAN không có đăng nhập: chỉ mở trong mạng công ty hoặc VPN.
- Người dùng chỉ đọc và đề xuất, chỉ người quản trị sửa được kho.

## Giấy phép

[MIT](LICENSE)
