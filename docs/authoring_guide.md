# Viết tài liệu cho kho

← [README](../README.md) · Dành cho **người viết tài liệu và quy trình (skill)**

**Mục đích:** viết sao cho AI tìm đúng và dùng đúng.

**Lợi ích:** câu trả lời trúng hơn, ít tốn token hơn, tài liệu không trùng lặp hay lỗi thời.

## Prompt cho AI Agent

**Viết một tài liệu mới:**

```text
Viết lại nội dung vừa trao đổi thành tài liệu cho kho team-brain:
1. Tìm trong kho trước. Đã có tài liệu cùng chủ đề thì bổ sung vào đó, không tạo file mới.
2. Chỉ ghi điều đã kiểm chứng, kèm cách kiểm và ngày. Bỏ mật khẩu, tên khách hàng, số liệu thật.
3. Đủ frontmatter (title, summary, tags, keywords, related_to), chia mục bằng ## và ###, khối code ghi tên ngôn ngữ.
4. Cho tôi xem trước khi lưu. Tôi không phải người quản trị thì gửi bằng `propose_knowledge`.
```

**Đưa tài liệu có sẵn vào kho:**

```text
Đưa các tài liệu trong "<THƯ MỤC NGUỒN>" vào kho ở "<KHO>" theo docs/authoring_guide.md của team-brain-mcp.
Lập danh sách file nguồn sẽ vào đâu cho tôi duyệt trước khi ghi.
```

**Tạo luật chung và từ đồng nghĩa:**

```text
Đọc danh sách file trong `skills/` và `knowledge_base/` tại "<KHO>", rồi tạo:
1. `INSTRUCTIONS.md` khoảng 1.000 ký tự: phạm vi kho, 3–4 quy tắc bắt buộc gọi `get_skill` và `search_knowledge`, một dòng "Skill map" nối loại việc với tên skill.
2. `synonyms.yaml` gồm `phrases:` và `tokens:`: từ viết tắt, mã nghiệp vụ, cách gọi thường ngày của team.
```

## Năm quy tắc

1. Tài liệu tra cứu vào `knowledge_base/`, quy trình từng bước vào `skills/`. Chỉ file `.md` được tìm thấy.
2. Tìm trước khi viết: có rồi thì bổ sung, không tạo thêm.
3. Mỗi mục `##`/`###` một ý. AI đọc theo từng mục, không đọc cả file.
4. `keywords` là những từ đồng nghiệp hay gõ khi gặp đúng vấn đề đó. Đừng nhồi từ chung chung.
5. Chỉ ghi điều đã kiểm chứng, kèm ngày.

## Đặt file ở đâu

| Thư mục | Để gì |
|---|---|
| `knowledge_base/architecture/` | Kiến trúc, luồng dữ liệu, bảng gốc |
| `knowledge_base/engines/` | Xử lý lõi liên phân hệ (`*_engine.md`, `*_process.md`) |
| `knowledge_base/modules/` | Nghiệp vụ, chứng từ, báo cáo theo phân hệ |
| `knowledge_base/layout/` | Giao diện, control, kiểm tra dữ liệu nhập |
| `knowledge_base/standards/` | Quy ước đặt tên, hiệu năng, lỗi hay gặp |
| `knowledge_base/testing/` | Mẫu kiểm thử, cách bàn giao kết quả |
| `skills/<lĩnh vực>/` | Quy trình từng bước cho một loại việc |

Tên file không dấu, chữ thường, **không trùng nhau trong toàn kho** (`snake_case` cho tài liệu, `kebab-case` cho skill). Nhắc tài liệu khác bằng `[[ten_file]]`.

## Khung một file

````markdown
---
title: "Tiêu đề ngắn, chứa từ khóa chính"
summary: "1–2 câu: tài liệu nói về gì"
tags: [postgresql, standards]
keywords: [từ đặc trưng tiếng Việt, tên bảng, mã nghiệp vụ]
aliases: [ten goi khac]
depends_on: [table_conventions]
related_to: [view_conventions]
source: manual              # hoặc db_autogen: sinh bằng script, sẽ bị ghi đè, đừng viết tay vào
last_verified: 2026-12-25   # ngày đối chiếu CẢ file với hệ thống thật; chưa chắc thì bỏ trống
when_to_use: "Dùng khi …"   # bắt buộc với file trong skills/, get_skill chọn theo dòng này
---

# Tiêu đề

## Mục tiêu
Tham chiếu tới [[view_conventions]].

```sql
SELECT 1;  -- khối code ghi đúng tên ngôn ngữ để search_knowledge(code=...) lọc được
```
````

- Danh mục dài chỉ để tra thì thêm `search_weight: 0.5` để xếp sau tài liệu giải thích.
- Nội dung dễ cũ đặt dưới tiêu đề có ngày: `### Hiện trạng (25/12/2026)`.
- Tài liệu trong `engines/` nên có: phạm vi, luồng xử lý, màn hình và chứng từ liên quan, bảng và hàm chính, lỗi hay gặp, SQL kiểm tra nhanh.

## Luật chung và từ đồng nghĩa

Hai file tùy chọn, đặt ngay trong thư mục kho:

- **`INSTRUCTIONS.md`** được nạp vào đầu mỗi phiên chat, nên viết ngắn (800–1.500 ký tự), theo kiểu mệnh lệnh. Sửa xong phải tải lại MCP.
- **`synonyms.yaml`** dạy từ viết tắt và cách gọi riêng, có hiệu lực sau 15 giây:

```yaml
phrases:                      # cụm từ, không phân biệt dấu
  "chot so": ["khoa so", "period_closing"]
tokens:                       # từ đơn
  ncc: ["vendor", "supplier"]
```

## Đối chiếu với CSDL thật

Cần mã nguồn (`git clone`). Script báo tên bảng, hàm, cột trong tài liệu không còn đúng với PostgreSQL:

```powershell
python scripts/check_kb_db.py --print-sql          # chạy câu SQL in ra bằng kết nối chỉ đọc, lưu kết quả ra file
python scripts/check_kb_db.py --snapshot <file>    # đối chiếu
python scripts/check_kb_db.py --stale-only         # chỉ nhắc mục quá hạn kiểm chứng, không cần DB
```

Mặc định nhắc mục `Hiện trạng` quá 30 ngày và file quá 90 ngày (`--stale-days`, `--verified-days`). Tên nhắc có chủ đích thì ghi vào `knowledge_base/.check_ignore.txt`.
