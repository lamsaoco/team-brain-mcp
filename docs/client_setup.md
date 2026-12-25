# Nối vào kho tri thức chung (dành cho đồng nghiệp)

Chọn **một** trong hai cách. `<SERVER>` là tên hoặc IP máy chủ, `<FILE>` là đường dẫn file kho; cả hai do người quản trị gửi.

| | Cách 1: Dán link | Cách 2: Cài trên máy |
|---|---|---|
| Cần có | Link máy chủ | File `team-brain-kb_<ngày>.zip` và `uv` |
| Khi ở ngoài công ty | Cần VPN | Dùng được cả khi không có VPN |
| Tri thức mới | Có ngay | Khi nhận file mới và chạy lại lệnh cài |
| Đề xuất, kinh nghiệm | Vào thẳng hàng chờ | Lưu trên máy, tự gửi khi vào được mạng công ty |
| Hợp với | Người làm ở văn phòng | Người hay đi khách hàng |

File kho chứa toàn bộ tri thức nội bộ: chỉ cài trên máy công ty, **không chép sang máy khách hàng**, không gửi tiếp cho người khác.

## Để AI Agent cài giúp

Bấm Copy, thay `<SERVER>` hoặc `<FILE>`, dán vào Claude Code / Antigravity / Cursor / VS Code.

**Cách 1: dán link**

```text
Hãy nối MCP `team-brain-mcp` của công ty vào ứng dụng AI này giúp tôi, địa chỉ: http://<SERVER>:8765/mcp
1. Kiểm tra máy tôi có mở được cổng 8765 của máy chủ không. Nếu không, dừng lại và nhắc tôi nối mạng công ty hoặc VPN.
2. Claude Code: chạy `claude mcp add --transport http --scope user team-brain-mcp http://<SERVER>:8765/mcp`.
   Ứng dụng khác: tìm file cấu hình MCP của nó, sao lưu, rồi thêm máy chủ HTTP tên `team-brain-mcp` với địa chỉ trên, đúng cú pháp của ứng dụng đó. Giữ nguyên các MCP khác.
3. Hướng dẫn tôi tải lại MCP, rồi gọi thử `list_catalog` để xác nhận.
```

**Cách 2: cài trên máy** (cài mới hay cập nhật đều dùng đoạn này)

```text
Hãy cài hoặc cập nhật MCP `team-brain-mcp` trên máy tôi từ file kho: <FILE>
1. Kiểm tra `uvx --version`. Chưa có thì cài uv theo hệ điều hành, rồi dùng đường dẫn đầy đủ của `uvx` cho bước 2.
2. Chạy lệnh sau (cần internet). Nếu lỗi, dừng lại và cho tôi xem nguyên văn lỗi.
   uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<FILE>"
3. Lệnh in ra một đoạn JSON. Nếu ứng dụng AI này chưa có mục `team-brain-mcp` giống như vậy: sao lưu file cấu hình MCP, rồi thêm (hoặc thay mục `team-brain-mcp` cũ) theo đoạn đó, đúng cú pháp của ứng dụng. Giữ nguyên các MCP khác.
4. Hướng dẫn tôi tải lại MCP, rồi gọi thử `list_catalog` để xác nhận.
```

## Tự làm bằng tay

**Cách 1:** thêm vào cấu hình MCP rồi tải lại.

```json
{ "mcpServers": { "team-brain-mcp": { "type": "http", "url": "http://<SERVER>:8765/mcp" } } }
```

**Cách 2:** mở PowerShell.

```powershell
# 1. Cài uv (chỉ lần đầu), xong mở lại PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 2. Cài hoặc cập nhật kho
uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp install "<FILE>"
```

3\. Chỉ lần đầu: chép đoạn JSON lệnh vừa in ra vào cấu hình MCP rồi tải lại. Với Claude Code, chạy lệnh này thay cho việc chép:

```powershell
claude mcp add --scope user team-brain-mcp -- uvx --offline --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp --data-dir "~/.team-brain-mcp/kb"
```

## Cần biết với cách 2

- **Cập nhật:** nhận file mới thì chạy lại lệnh 2, không cần sửa cấu hình hay tắt AI. Xong thì tải lại MCP để dùng cả bản chương trình mới.
- **Mạng:** chỉ lệnh cài cần internet. Mở MCP hằng ngày không cần vào GitHub hay mạng công ty.
- **Đừng sửa file trong `~/.team-brain-mcp/kb`:** lần cập nhật sau sẽ ghi đè. Muốn sửa thì nói với AI "gửi đề xuất sửa kho".
- **Đề xuất:** hỏi "đề xuất của tôi tới đâu rồi" để xem mục nào chưa gửi, đang chờ duyệt hay đã duyệt.
- **MCP báo lỗi không khởi động được** (ví dụ sau khi nâng cấp hoặc dọn bộ nhớ đệm của `uv`): chạy lại lệnh 2.
- **Gỡ:** xóa mục `team-brain-mcp` trong cấu hình và thư mục `~/.team-brain-mcp`. Đề xuất chưa gửi cũng nằm trong thư mục này.
