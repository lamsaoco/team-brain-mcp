# Bên trong chương trình

← [README](../README.md) · Dành cho **lập trình viên**

**Mục đích:** hiểu nhanh chương trình để sửa hoặc mở rộng.

**Lợi ích của thiết kế này:** chỉ cần Python và SQLite, không cần Vector DB hay API; tra một lượt khoảng 0,2 giây; sửa file `.md` là có hiệu lực, không phải khởi động lại.

## Prompt cho AI Agent

```text
Sửa team-brain-mcp: <MÔ TẢ>.
Đọc docs/architecture.md và file liên quan trong src/team_brain_mcp/ trước. Giữ thay đổi nhỏ, thêm test cho phần mới.
Chạy `uv run pytest -q` đến khi đạt. Tăng version ở pyproject.toml, src/team_brain_mcp/__init__.py, uv.lock. Chưa commit khi tôi chưa đồng ý.
```

## Các phần

| File trong `src/team_brain_mcp/` | Việc |
|---|---|
| `server.py` | Lệnh, công cụ MCP, vòng đời máy chủ |
| `indexer.py` | Lập chỉ mục, tìm kiếm, chọn skill, liên kết tài liệu |
| `sync.py` | Tìm thư mục kho, phát hiện thay đổi, kho Git |
| `contrib.py` | Đề xuất: lưu, xuất file, gộp, từ chối, che mật khẩu |
| `package.py` | `pack` và `install`: kho dưới dạng một file zip |
| `apps.py` | Thêm vào ứng dụng AI khi `install`; trang hướng dẫn khi mở link LAN |
| `outbox.py` | Bản cài trên máy tự gửi đề xuất về máy LAN khi có mạng |
| `update.py` | Bản cài trên máy tự lấy phiên bản mới từ GitHub |
| `layout_tools.py` | 4 công cụ layout |

## Lập chỉ mục

1. Quét file `.md` trong `knowledge_base/` và `skills/`, đọc frontmatter.
2. Cắt theo `##`/`###` thành từng mục (không cắt nhầm dấu `#` trong khối code), tách riêng khối code.
3. Nối liên kết `[[...]]`, `depends_on`, `related_to` hai chiều.
4. Ghi tất cả trong một giao dịch. Mã băm của thư mục không đổi thì lần sau bỏ qua bước này.

Mỗi 15 giây một luồng nền kiểm tra lại. Bảng trong `team_brain.db`:

| Bảng | Nội dung |
|---|---|
| `metadata`, `skills_fts` | Thông tin tài liệu; chỉ mục chọn skill |
| `chunks`, `chunks_fts` | Từng mục và chỉ mục toàn văn, có cả bản bỏ dấu |
| `code_samples`, `code_samples_fts` | Khối code |
| `edges` | Liên kết giữa các tài liệu |
| `index_state` | Phiên bản cấu trúc, mã băm thư mục |

## Tìm kiếm

1. Bỏ dấu, bỏ từ nối, thêm từ đồng nghĩa (từ điển sẵn có và `synonyms.yaml`).
2. Tìm mục chứa đủ các ý; thiếu thì nới ra mục chứa một phần.
3. Chấm lại điểm: `(BM25 + tiêu đề khớp + mã kỹ thuật khớp + cụm từ khớp) × độ phủ ý × search_weight`, trừ điểm đoạn mở đầu quá ngắn.
4. Mỗi tài liệu góp tối đa 2 mục ở lượt đầu, để kết quả không dồn vào một file.

Kho tìm theo từ, không dùng embedding: đã đo thử, thêm embedding không tốt hơn nhắc AI viết lại câu hỏi bằng thuật ngữ. Bộ câu hỏi kiểm chất lượng tìm kiếm gắn với kho riêng nên không nằm trên GitHub.

## Chạy an toàn

- **Nhiều người cùng lúc:** mỗi luồng một kết nối SQLite (WAL); máy LAN không giữ phiên, khởi động lại không ai bị rớt.
- **Kho trên ổ mạng hoặc chỉ đọc:** chỉ mục tự chuyển về `~/.cache/team-brain-mcp/` vì SQLite dễ hỏng qua mạng.
- **Máy LAN không có đăng nhập** nên không bao giờ mở công cụ duyệt, kể cả khi có `--admin`; và cũng không có chức năng tải kho về.
- **File zip** được kiểm đường dẫn trước khi giải nén; cập nhật chỉ xóa file do gói trước mang tới.

## Vì sao không đọc thẳng file `.md` hay chỉ dùng MCP cơ sở dữ liệu?

| | Đọc file `.md` | MCP cơ sở dữ liệu | team-brain-mcp |
|---|---|---|---|
| Biết quy ước, lý do, lỗi hay gặp | Có, nếu mở đúng file | Không | Có |
| Token | Đọc cả file | Dò nhiều bảng mỗi phiên | Đọc đúng mục |
| Hỏi tiếng Việt, từ đồng nghĩa | Không | Không | Có |
| Dữ liệu thật tại thời điểm hỏi | Không | Có | Không |

Dùng tốt nhất khi kết hợp: tra kho để biết đúng bảng, đúng hàm; rồi kiểm lại bằng 1–2 câu SQL trên CSDL thật.

## Phát triển

```powershell
git clone https://github.com/lamsaoco/team-brain-mcp.git
cd team-brain-mcp
uv sync --extra dev
uv run pytest -q
```

- **Sửa code thì phải tăng version** ở ba chỗ (`pyproject.toml`, `__init__.py`, `uv.lock`), nếu không máy người dùng vẫn chạy bản cũ: tự cập nhật chỉ nhìn số version trong `pyproject.toml`. Chỉ sửa `docs/` thì không cần.
- Đẩy version mới lên `main` là phát hành: máy đang mở ứng dụng AI tự tải trong khoảng một giờ, dùng từ lần mở sau. Máy người dùng chạy thử `--version` trước khi thay, nên bản không cài hoặc không khởi động được sẽ bị bỏ qua; lỗi khác thì vẫn tới tay họ, vì vậy chỉ đẩy khi kiểm thử đạt.
- Máy LAN không tự cập nhật khi đang chạy: khởi động lại để lấy bản mới.
- Dữ liệu của team nằm trong `.gitignore`, không đưa lên GitHub.
