<p align="center">
  <img src="docs/assets/hero_banner.png" alt="team-brain-mcp" width="100%">
</p>

<p align="center">
  <a href="https://github.com/lamsaoco/team-brain-mcp/actions/workflows/ci.yml"><img src="https://github.com/lamsaoco/team-brain-mcp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/version-0.11.2-6366f1" alt="Version 0.11.2">
  <img src="https://img.shields.io/badge/python-3.10%2B-06b6d4" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/transport-stdio%20%7C%20LAN%20HTTP-059669" alt="stdio and LAN HTTP">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#prompt-cho-ai-agent">Prompt AI</a> ·
  <a href="#cài-đặt">Cài đặt</a> ·
  <a href="#thống-kê-sử-dụng-dashboard">Dashboard</a> ·
  <a href="#công-cụ-và-lệnh">Công cụ và lệnh</a> ·
  <a href="#tài-liệu">Tài liệu</a> ·
  <a href="#an-toàn">An toàn</a>
</p>

**team-brain-mcp** là kho tri thức chung của team dành cho ứng dụng AI. Bạn hỏi như bình thường, AI tự tra tài liệu và làm theo quy trình của team thay vì đoán. Kho là các file Markdown nằm trên máy bạn hoặc máy chủ trong mạng công ty, kèm sẵn bộ công cụ cho layout BRAVO 10R2.

## Điểm nổi bật

| | |
|---|---|
| ⚡ **Tìm kiếm tiếng Việt siêu tốc** | Chỉ mục **SQLite FTS5 WAL** + bỏ dấu + từ đồng nghĩa (`synonyms.yaml`), không cần Vector DB hay API key. |
| 🕸️ **GraphRAG nhẹ & Tiết kiệm token** | Cắt nhỏ theo heading (`get_chunk`), duyệt liên kết 2 chiều `[[wikilink]]` (`get_related`), tách riêng tủ code mẫu. |
| 🎯 **Điều phối Skill tự động** | AI tự chọn đúng quy trình của team (`get_skill` theo `when_to_use`) thay vì làm theo thói quen chung. |
| 🚀 **Cài 1 lệnh cho 6 ứng dụng AI** | `uvx ... install` tự thêm vào **Claude Code, Antigravity, Cursor, VS Code, Claude Desktop, Codex** (dùng được cả offline). |
| 👥 **Dùng chung LAN & Duyệt đề xuất** | Bật `--lan` chia sẻ cả phòng ban qua 1 link HTTP; ai cũng gửi được đề xuất (`propose_knowledge`), quản trị duyệt (`review_knowledge`). |
| 📊 **[Dashboard](#thống-kê-sử-dụng-dashboard) tích hợp sẵn** | Chỉ ra phần đang tốt và phần cần điều chỉnh: tài liệu, skill, công cụ nào hay dùng hoặc bỏ không, câu hỏi nào không ra kết quả. 17 phong cách, chạy offline. |
| 🔄 **Tự cập nhật** | Có bản mới trên GitHub là tự tải ở nền, lần sau mở ứng dụng AI là dùng được. Bản mới chạy thử không được thì giữ nguyên bản đang dùng. |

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
- **Tùy chọn của lệnh:** `--days <số ngày>` (`0` = tất cả), `--json`, `--open`.
- Số liệu lấy từ nhật ký trên máy chạy kho: thời điểm, công cụ, **câu tra cứu**, tài liệu đã mở. Không ghi ai hỏi, không ghi hội thoại với AI. Đặt `KB_USAGE_LOG=0` để tắt nhật ký.

**Trang có gì:**

| Phần | Cho biết |
|---|---|
| **Tổng quan** | Lượt gọi, tỷ lệ tìm xong có mở tài liệu, tỷ lệ tài liệu được dùng tới, tỷ lệ mô tả việc mà ra ngay skill. Hai danh sách **Cần điều chỉnh** và **Đang tốt**, bấm "Xem" để tới đúng chỗ |
| **Hoạt động** | Xu hướng 14 ngày gần nhất, khung giờ dùng trong tuần |
| **Tài liệu** | Dùng nhiều nhất, hay hiện ra nhưng không ai mở, mức dùng theo thư mục, chưa dùng tới, quá 90 ngày chưa kiểm chứng |
| **Skill và công cụ** | Skill dùng nhiều nhất, tỷ trọng từng công cụ, skill và công cụ chưa dùng tới |
| **Câu hỏi** | Tìm xong không mở tài liệu nào, việc chưa khớp rõ skill nào, câu hỏi không ra kết quả |

**Cách đọc:** số kèm dấu ⚠ trên menu là số điểm cần điều chỉnh của phần đó. Thẻ tỷ lệ có dấu ⚠ khi thấp hơn mức tốt: 60% với tài liệu, 80% với skill.

**Trên thanh đầu trang:** chọn kỳ `7 ngày` / `30 ngày` / `Tất cả`, chọn phong cách, đổi `Tự động` / `Sáng` / `Tối`, tải số liệu dạng JSON. Trình duyệt nhớ phong cách bạn chọn.

| Nhóm | Phong cách |
|---|---|
| **Nhẹ nhàng** | Tối giản (mặc định), Trầm lặng, Biển xanh, Thiên nhiên, Ấm áp |
| **Cá tính** | Nghệ thuật, Thanh lịch, Công nghệ, Ngọt ngào |
| **Sôi nổi** | Năng động, Rực rỡ |
| **Anime, manga** | Manga, Naruto, One Piece, Tokyo Ghoul, Dragon Ball |
| **Thể thao** | Bóng đá |

<p align="center">
  <a href="docs/assets/dashboard_looks.jpg"><img src="docs/assets/dashboard_looks.jpg" alt="Sáu phong cách của dashboard: Nghệ thuật, Công nghệ, Thiên nhiên, Naruto, Dragon Ball, Bóng đá" width="720"></a><br>
  <sub>Nghệ thuật, Công nghệ, Thiên nhiên, Naruto, Dragon Ball, Bóng đá. Tranh là fan art tự vẽ, không phải hình chính thức; tên và nhân vật thuộc về tác giả của từng bộ truyện.</sub>
</p>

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

## Công cụ và lệnh

AI tự gọi các công cụ này, bạn không cần nhớ tên:

| Công cụ | Dùng để |
|---|---|
| `get_skill` | Chọn quy trình của team khớp với việc cần làm |
| `search_knowledge` | Tìm trong kho, có dấu hay không dấu, tìm được cả code mẫu |
| `get_chunk` · `read_document` | Đọc một mục · đọc cả tài liệu |
| `get_related` | Xem các tài liệu liên quan |
| `list_catalog` | Xem danh mục tài liệu và skill |
| `propose_knowledge` · `my_knowledge_requests` | Gửi đề xuất bổ sung kho · xem kết quả duyệt |
| `review_knowledge` | Duyệt đề xuất, chỉ người quản trị có |
| `layout_decode` · `layout_encode` | Mở layout BRAVO 10R2 ra XML · đóng gói lại. Layout lấy từ DB qua MCP `postgres` |
| `layout_lint` · `gen_registration_sql` | Kiểm lỗi layout · sinh script đăng ký chức năng |

Lệnh bạn có thể tự chạy, viết sau `uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp`:

| Lệnh | Dùng để |
|---|---|
| `install "<file zip>"` | Cài hoặc cập nhật kho từ file |
| `init "<thư mục>"` | Lập kho mới có file mẫu |
| `pack --data-dir "<KHO>"` | Đóng gói kho thành file zip để gửi đồng nghiệp |
| `--lan --data-dir "<KHO>"` | Mở kho cho cả mạng công ty, in ra link |
| `stats --data-dir "<KHO>" --open` | Mở dashboard |
| `--version` | Xem phiên bản |

Đủ tham số và biến môi trường: [Tra cứu lệnh, công cụ, cấu hình](docs/reference.md).

## Tự cập nhật

Từ bản 0.10.0, chương trình cài từ GitHub tự kiểm tra bản mới mỗi giờ tối đa một lần khi có mạng. Thoát hẳn rồi mở lại ứng dụng AI là dùng bản mới, dashboard từng mở trước đó cũng đổi sang giao diện mới. Đặt `KB_AUTO_UPDATE=0` để tắt. Kho tri thức không tự cập nhật theo cách này: dùng link LAN thì luôn là bản mới nhất, dùng file thì chạy lại `install` khi nhận file mới.

## An toàn

- GitHub chỉ có chương trình. **Kho tri thức không nằm trên GitHub**, nó ở máy của bạn.
- Đoạn tài liệu AI đọc sẽ được gửi tới hãng AI bạn dùng: chỉ dùng tài khoản công ty cho phép.
- Link LAN không có đăng nhập: chỉ mở trong mạng công ty hoặc VPN. Ai có link cũng xem được `/stats`, gồm cả câu tra cứu và việc người dùng đã hỏi.
- Người dùng chỉ đọc và đề xuất, chỉ người quản trị sửa được kho.

## Giấy phép

[MIT](LICENSE)
