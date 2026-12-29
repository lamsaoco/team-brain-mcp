# Cài đặt

← [README](../README.md) · Dành cho **đồng nghiệp** · 2 phút

**Mục đích:** thêm kho tri thức của team vào ứng dụng AI bạn đang dùng.

**Lợi ích:** AI trả lời theo tài liệu nội bộ thay vì đoán, làm theo quy trình của team, và bạn góp lại được kinh nghiệm của mình.

Người quản trị gửi bạn một **link** hoặc một **file**:

| | Có link | Có file kho `.zip` |
|---|---|---|
| Dùng được ở đâu | Mạng công ty hoặc VPN | Mọi nơi, kể cả ở khách hàng |
| Cần cài gì | Không | Một lệnh |
| Kho cập nhật | Tự động | Chạy lại lệnh với file mới |
| Chương trình cập nhật | Người quản trị lo | Tự động từ bản 0.10.0 |
| Claude Desktop | Không dùng được | Dùng được |

## Có link

Mở link bằng trình duyệt. Trang hiện ra có sẵn **prompt cho AI Agent**, lệnh và nút bấm cho từng ứng dụng. Làm xong thì mở lại ứng dụng AI.

## Có file kho

### Prompt cho AI Agent

Dán vào ứng dụng AI, AI sẽ hỏi bạn để file kho ở đâu. Cài mới hay cập nhật đều dùng đoạn này.

```text
Cài MCP team-brain-mcp cho tôi:
1. Hỏi tôi đang để file kho team-brain-kb_*.zip ở đâu và chờ tôi trả lời, đừng tự đoán thư mục.
2. Chưa có lệnh `uvx` thì cài uv: https://docs.astral.sh/uv/getting-started/installation/
3. Chạy, thay phần trong ngoặc kép bằng đường dẫn tôi đưa: uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<đường dẫn đầy đủ tới file zip>"
4. Cho tôi xem kết quả, rồi nhắc tôi thoát hẳn và mở lại ứng dụng AI.
```

### Tự làm

1. Lưu file kho vào thư mục bạn muốn, không giải nén.
2. Mở PowerShell, chạy (thay phần trong ngoặc kép bằng đường dẫn tới file):

   ```powershell
   uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<đường dẫn file zip>"
   ```

3. Thoát hẳn ứng dụng AI rồi mở lại.

Lệnh tự thêm kho vào Claude Code, Antigravity, Cursor, VS Code (Copilot), Claude Desktop và Codex nếu máy có. File cấu hình cũ được giữ lại một bản đuôi `.team-brain.bak`.

**Báo không nhận ra `uvx`:** chạy hai dòng này rồi chạy lại lệnh trên.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
$env:Path = "$HOME\.local\bin;$env:Path"
```

## Kiểm tra

Hỏi AI: "Kho team-brain đang có những tài liệu và skill nào?" AI gọi công cụ `list_catalog` và liệt kê được là xong. Đọc tiếp: [Dùng kho hằng ngày](user_guide.md).

## Cập nhật chương trình

Từ bản 0.10.0, chương trình tự tải bản mới ở nền khi có mạng. Lần sau mở lại ứng dụng AI là dùng bản mới, không phải làm gì.

**Đã cài bản cũ hơn:** chạy lệnh này một lần, rồi thoát hẳn và mở lại ứng dụng AI. Không cần file kho.

```powershell
uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp --version
```

## Sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Không mở được link | Nối mạng công ty hoặc VPN. Vẫn không được thì báo người quản trị |
| Mở được link, AI lại báo lỗi | Địa chỉ trong ứng dụng AI phải là `http://` và kết thúc bằng `/mcp` |
| Không thấy file kho | Ghi rõ đường dẫn ở cuối lệnh: `install "D:\...\team-brain-kb_....zip"` |
| Ứng dụng AI không được tự thêm | Thêm `--manual` vào cuối lệnh để lấy đoạn cấu hình, rồi [dán tay](reference.md#5-cấu-hình-của-từng-ứng-dụng-ai) |
| Claude Desktop không thấy MCP | Thoát hẳn ở khay hệ thống, chạy lại lệnh cài, rồi mở lại |
| Lỗi chứng chỉ (`certificate`, `UnknownIssuer`) | Chạy `$env:UV_SYSTEM_CERTS="1"` rồi chạy lại lệnh cài |
| Đang dùng tốt bỗng không mở được | Chạy lại lệnh cài |
| AI không tự tra kho | Xem [Để AI luôn tra kho trước](user_guide.md#để-ai-luôn-tra-kho-trước) |

**Lưu ý:** file kho là tài liệu nội bộ. Chỉ cài trên máy công ty, không chép sang máy khách hàng, không chuyển tiếp.
