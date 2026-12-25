# Dùng kho hằng ngày

← [README](../README.md) · Dành cho **đồng nghiệp đã cài xong** · Chưa cài: [Cài đặt](client_setup.md)

**Mục đích:** hỏi và nhờ AI làm việc dựa trên tài liệu, quy trình đã kiểm chứng của team.

**Lợi ích:** đỡ phải lục tài liệu hay hỏi lại người khác, việc làm ra đúng chuẩn chung, kinh nghiệm của bạn được giữ lại cho cả team.

## Prompt mẫu

```text
# Tra cứu
Công nợ quá hạn tính thế nào? Cho biết tên tài liệu và ngày kiểm chứng.
Hàm nào ghi vào bảng <TÊN BẢNG>?
Màn hình <MÃ MÀN HÌNH> bắt buộc nhập những cột nào? Tra trong danh mục DB.
Thông báo này do đâu: "<dán nguyên văn>"

# Nhờ làm việc theo quy trình của team
Lập phương án cho yêu cầu mới sau: <...>
Viết hàm PostgreSQL tính <...>, làm theo skill của team.
Thêm một cột vào lưới của layout <...>.
Báo cáo <...> chạy chậm, tìm nguyên nhân.
So sánh hàm trong file với DB trước khi ghi đè.
Tạo dữ liệu mẫu để test <...>.

# Góp kinh nghiệm
Vừa tìm ra nguyên nhân lỗi này. Gửi đề xuất bổ sung vào kho, kèm cách tôi đã kiểm tra.
Đề xuất của tôi tới đâu rồi?
```

## Hỏi sao cho trúng

- Đưa mã cụ thể: tên màn hình, bảng, hàm, mã chứng từ, nguyên văn thông báo lỗi.
- Kho tìm theo **từ**, không đoán ý. Kết quả lạc đề thì thêm thuật ngữ, ví dụ "khóa sổ" thay cho "không sửa được phiếu".
- Hỏi từng việc một.
- AI chưa làm theo quy trình thì nhắc: "Gọi `get_skill` cho việc: …"

## Đọc câu trả lời

- Kho viết theo bản chuẩn, hệ thống của khách hàng có thể đã sửa khác. **Đối chiếu DB thật trước khi chạy script hay kết luận lỗi.**
- "Ghi chú chưa duyệt" là ghi chú của chính bạn, chưa ai kiểm lại.
- Nghi ngờ thì hỏi: "Ý này lấy từ tài liệu nào?" Không chỉ ra được nghĩa là AI đang đoán.

## Góp kinh nghiệm

**Nên gửi:** tài liệu sai hoặc cũ; lỗi khó vừa gỡ xong; cách làm tốt hơn đã thử. **Không gửi:** việc riêng của một khách hàng, điều chưa thử, mật khẩu, tên khách hàng, số liệu thật.

AI soạn nội dung và cho bạn xem trước khi gửi. Sau đó:

| Cách cài | Đề xuất đi đâu |
|---|---|
| Qua link | Vào thẳng hàng chờ của người quản trị |
| Từ file kho | Lưu trên máy bạn. Nói "xuất file kinh nghiệm", gửi file đó cho người quản trị rồi báo AI "đã gửi". Công ty có máy LAN thì đề xuất tự gửi khi bạn vào mạng |

## Để AI luôn tra kho trước

Thêm dòng này vào file luật chung của ứng dụng AI:

```text
Việc liên quan đến BRAVO (nghiệp vụ, bảng, hàm, layout, báo cáo, kiểm thử): luôn gọi team-brain-mcp trước (get_skill, search_knowledge) rồi mới dùng công cụ khác. Trả lời kèm tên tài liệu đã dùng.
```

| Ứng dụng | Chỗ đặt |
|---|---|
| Claude Code | `C:\Users\<TÊN>\.claude\CLAUDE.md` |
| Antigravity | `C:\Users\<TÊN>\.gemini\config\GEMINI.md` |
| Cursor, VS Code, Codex | Mục Rules hoặc Custom Instructions trong cài đặt |

## Khi chưa như ý

| Hiện tượng | Cách xử lý |
|---|---|
| AI trả lời mà không tra kho | Nhắc "tra team-brain trước", hoặc thêm dòng ở mục trên |
| AI nói không có, bạn tin là có | Thử thuật ngữ khác, hoặc hỏi "liệt kê tài liệu về phân hệ …" |
| Cần danh sách đầy đủ mà AI trả lời chung chung | Thêm "tra trong danh mục DB" |
| Tài liệu khác với hệ thống thật | Tin hệ thống thật, rồi gửi đề xuất sửa |
| Mất kết nối | Xem [Sự cố khi cài đặt](client_setup.md#sự-cố) |
