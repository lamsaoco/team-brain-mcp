# Quản trị kho

← [README](../README.md) · Dành cho **người giữ kho gốc**

**Mục đích:** đưa kho tới đồng nghiệp, thu kinh nghiệm về và giữ kho luôn đúng.

**Lợi ích:** bạn chỉ nói bằng lời và quyết định, AI làm phần còn lại. Không gì vào kho khi bạn chưa đồng ý.

`<KHO>` là thư mục chứa `knowledge_base` và `skills`, ví dụ `D:/TeamBrain`.

## Prompt cho AI Agent

```text
# Duyệt kinh nghiệm
Có đề xuất nào chờ duyệt không? Đối chiếu từng mục với kho, khuyến nghị nhận hay từ chối, rồi chờ tôi quyết.
Gộp các file kinh nghiệm ở "<THƯ MỤC>".

# Đóng gói kho để gửi đồng nghiệp (file nằm ở Desktop)
Chạy: uvx --refresh --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp pack --data-dir "<KHO>" --out "$env:USERPROFILE\Desktop"

# Xem kho còn thiếu gì
Đọc "<KHO>\.cache\usage_log.jsonl", 7 ngày gần nhất. Liệt kê câu hỏi không ra kết quả hoặc bị hỏi lại nhiều lần, rồi đề xuất nên bổ sung gì. Chưa sửa gì khi tôi chưa đồng ý.
```

## Chuẩn bị (một lần)

Thêm `--admin` vào cấu hình MCP **trên máy bạn** để có công cụ duyệt, rồi tải lại MCP:

```json
{
  "mcpServers": {
    "team-brain-mcp": {
      "command": "uvx",
      "args": [
        "--from", "https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip",
        "team-brain-mcp", "--data-dir", "<KHO>", "--admin"
      ]
    }
  }
}
```

Kho nằm ở máy khác thì chia sẻ thư mục cho riêng bạn, để `<KHO>` là `//TEN-MAY/TeamBrain`. Đừng dùng ổ ánh xạ kiểu `Z:\`, chỉ mục có thể hỏng khi hai máy cùng ghi.

## Đưa kho tới đồng nghiệp

Chọn một hoặc dùng cả hai:

| | Link LAN | File kho |
|---|---|---|
| Bạn làm | [Mở kho qua LAN](server_setup.md), gửi link | Đóng gói (prompt trên), gửi file |
| Khi sửa kho | Mọi người thấy ngay | Gửi file mới |
| Kinh nghiệm | Tự vào hàng chờ | Đồng nghiệp gửi file lại |
| Hợp với | Người ở văn phòng, có VPN | Người hay đi khách hàng, dùng Claude Desktop |

File kho **không kèm layout** của chương trình: khi cần, AI lấy bản mới nhất từ DB qua MCP `postgres`. Tùy chọn của `pack`: `--with-layouts` đóng gói cả `layouts_xml/`, gần như trọn bộ giao diện, chỉ gửi khi thật cần; `--send-to http://<SERVER>:8765` để đề xuất của người dùng file tự gửi về máy LAN.

Tin nhắn mẫu:

```text
Gửi bạn file kho tri thức. Lưu vào Downloads rồi làm theo trang này, một lệnh là xong:
https://github.com/lamsaoco/team-brain-mcp/blob/main/docs/client_setup.md
Tài liệu nội bộ: chỉ dùng trên máy công ty, đừng chuyển tiếp.
```

## Duyệt kinh nghiệm

AI nhắc bạn mỗi ngày một lần khi có mục chờ. Trước khi gộp, xem ba điểm:

1. **Đã kiểm chưa?** `verified = false` là người gửi không kèm cách kiểm tra.
2. **Dùng chung được không?** Việc riêng của một khách hàng thì từ chối.
3. **Có lộ gì không?** Hệ thống tự che mật khẩu, nhưng không nhận ra tên khách hàng hay số liệu thật.

Gộp nhầm thì lấy lại bản cũ trong `<KHO>\_contrib\replaced`.

## Xem kho được dùng ra sao

Dashboard cho biết tài liệu, skill nào hay dùng, câu nào không ra kết quả, tài liệu nào quá 90 ngày chưa kiểm chứng.

- **Kho mở qua LAN:** mở `http://<SERVER>:8765/stats`. Ai có link cũng xem được trang này.
- **Kho trên máy bạn:**

```powershell
uvx --from https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip team-brain-mcp stats --data-dir "<KHO>" --open
```

Muốn AI đọc nhật ký và đề xuất nên bổ sung gì thì dùng prompt "Xem kho còn thiếu gì" ở đầu trang.

## Sửa và sao lưu

- **Sửa:** nói "lưu kinh nghiệm này vào kho", hoặc sửa thẳng file `.md`. Có hiệu lực sau khoảng 15 giây. Cách viết: [Viết tài liệu cho kho](authoring_guide.md).
- **Sao lưu:** kho không có trên GitHub, mất thư mục là mất hết. Mỗi lần đóng gói, giữ một file zip ở ổ khác. Muốn giữ cả lịch sử duyệt thì chép thêm `<KHO>\_contrib`.
