# Bộ Prompt Chuẩn cho AI Agent (`team-brain-mcp`)

> **Cách dùng:** Bấm nút **Copy** ở khung Prompt tương ứng rồi dán thẳng vào cửa sổ chat của **Antigravity / Claude Code / Cursor / VS Code**. AI Agent sẽ tự thực thi toàn bộ các bước cài đặt, cấu hình và vận hành giúp bạn.

← [Quay lại README chính](../README.md)

---

## 1. Prompt cài đặt mới từ đầu (A–Z)

Dùng khi bạn **chưa cài gì trên máy** và muốn AI tự cài `uv`, khởi tạo thư mục kho tri thức (hoặc gắn thư mục đã có) rồi tự nối vào ứng dụng AI:

```text
Hãy cài đặt và kết nối MCP server `team-brain-mcp` từ GitHub `https://github.com/lamsaoco/simple_mcp_server.git` giúp tôi theo đúng các bước sau:
1. Kiểm tra máy đã có `uv` / `uvx` chưa; nếu chưa có thì tự cài đặt `uv` phù hợp với hệ điều hành hiện tại.
2. Dùng thư mục kho tri thức tại: "<ĐIỀN_ĐƯỜNG_DẪN_THƯ_MỤC_CỦA_BẠN, ví dụ D:/MyTeamBrain>".
   - Nếu thư mục này chưa có `knowledge_base/` hoặc `skills/`, chạy lệnh:
     `uvx --from git+https://github.com/lamsaoco/simple_mcp_server.git team-brain-mcp init "<ĐƯỜNG_DẪN>"`
     để tạo sẵn khung và file mẫu (tuyệt đối không ghi đè file `.md` đang có).
3. Tìm file cấu hình MCP hiện tại của ứng dụng AI này (ví dụ `mcp_config.json`, `.claude.json` hoặc `mcp.json`), sao lưu an toàn rồi thêm mục `"team-brain-mcp"` chạy bằng `uvx --from git+https://github.com/lamsaoco/simple_mcp_server.git team-brain-mcp --data-dir "<ĐƯỜNG_DẪN>"` (giữ nguyên toàn bộ các MCP server khác đang có).
4. Kiểm tra lệnh `uvx --from git+https://github.com/lamsaoco/simple_mcp_server.git team-brain-mcp --help` chạy thành công.
5. Báo lại ngắn gọn bằng tiếng Việt dễ hiểu: bạn đã làm gì, tôi cần bấm Reload / khởi động lại ứng dụng ở đâu, và gợi ý 2 câu chat mẫu để tôi thử ngay.
```

---

## 2. Prompt đổi sang kho `knowledge_base/` & `skills/` khác (hoặc chạy song song nhiều kho)

```text
Hãy giúp tôi cập nhật cấu hình MCP `team-brain-mcp`:
- [Chọn 1 trong 2]:
  (A) Đổi thư mục `--data-dir` của `team-brain-mcp` sang thư mục mới: "<ĐƯỜNG_DẪN_MỚI>".
  (B) Giữ nguyên `team-brain-mcp` cũ và thêm một MCP mới tên `"team-brain-<TÊN_DỰ_ÁN>"` trỏ tới: "<ĐƯỜNG_DẪN_MỚI>" (hoặc biến môi trường `KB_REPO_URL` = "<URL_GIT_KB_RIÊNG>").
- Kiểm tra thư mục mới đã có `knowledge_base/` và `skills/` hợp lệ chưa; giữ nguyên mọi MCP server khác trong file cấu hình JSON.
- Sau khi sửa xong, hướng dẫn tôi cách Reload MCP để dùng ngay.
```

---

## 3. Prompt bật máy chủ dùng chung cho cả phòng ban qua mạng LAN (`--lan`)

```text
Hãy khởi chạy `team-brain-mcp` ở chế độ máy chủ LAN bằng lệnh:
`uvx --from git+https://github.com/lamsaoco/simple_mcp_server.git team-brain-mcp --lan --port 8765 --data-dir "<ĐƯỜNG_DẪN_THƯ_MỤC_KB>"`
Sau đó gửi lại cho tôi đúng đoạn JSON cấu hình có IP LAN để tôi copy gửi cho các đồng nghiệp trong phòng dán vào ứng dụng AI của họ (không cần cài gì trên máy đồng nghiệp).
```

---

## 4. Bộ câu chat sử dụng hằng ngày (HDSD nhanh)

```text
# 1. Xem trong kho tri thức & skills hiện đang có gì:
"Hãy dùng team-brain-mcp liệt kê toàn bộ tài liệu và skill hiện có, tóm tắt ngắn gọn cho tôi."

# 2. Hỏi đáp dựa trên tài liệu nội bộ của team (không để AI tự bịa):
"Trước khi trả lời, hãy tra cứu trong team-brain-mcp về chủ đề <TÊN_CHỦ_ĐỀ> và trích dẫn nguồn tài liệu."

# 3. Nhờ AI làm việc theo đúng quy trình (Skill) của team:
"Hãy gọi get_skill trong team-brain-mcp để áp dụng đúng quy trình của team cho việc: <MÔ_TẢ_CÔNG_VIỆC>."

# 4. Nhờ AI tự viết tài liệu mới nạp vào kho tri thức:
"Hãy tóm tắt nội dung vừa trao đổi / file đính kèm thành 1 file Markdown chuẩn YAML frontmatter (title, summary, tags, keywords, related_to) và lưu vào đúng thư mục con trong knowledge_base/ của team-brain-mcp."
```

---

## 5. Prompt để AI Agent tự nạp & phân loại tài liệu chuẩn hóa

Dùng khi giao cho AI Agent tự biên tập tài liệu mới vào kho tri thức (xem chi tiết quy chuẩn tại [docs/authoring_guide.md](authoring_guide.md)):

```text
Hãy tổ chức và ghi các tài liệu Markdown vào đúng cây danh mục chuẩn của `team-brain-mcp` (`knowledge_base/{architecture,modules,layout,standards,testing}/` cho tri thức tham chiếu và `skills/<domain>/` cho quy trình thao tác). Đảm bảo tên file không dấu, stem duy nhất trên toàn kho; mỗi file có đầy đủ YAML frontmatter (`title`, `summary`, `tags`, `keywords`, `aliases`, `related_to`/`depends_on`; file trong `skills/` bắt buộc có `when_to_use`) chỉ chứa từ khóa đặc thù của chủ đề đó; chia section rõ theo `##`/`###`, gắn `[[wikilink]]` liên kết tài liệu liên quan và khai báo đúng ngôn ngữ cho mọi fenced code block. Sau khi ghi xong, kiểm tra lại tìm kiếm bằng `search_knowledge` và `get_related`.
```

---

## 6. Prompt để AI tự tạo `INSTRUCTIONS.md` & `synonyms.yaml` cho dự án của bạn

Dùng sau khi đã nạp bộ `knowledge_base/` & `skills/` riêng vào `<KB_DATA_DIR>` để AI tự tổng hợp luật bắt buộc & bảng từ đồng nghĩa đặc thù:

```text
Hãy đọc danh sách các file hiện có trong thư mục `skills/` và `knowledge_base/` tại "<ĐƯỜNG_DẪN_KB_DATA_DIR>", sau đó tạo giúp tôi:
1. File `INSTRUCTIONS.md` (giữ gọn khoảng 1.000–1.500 ký tự) mô tả ngắn gọn phạm vi dự án, 3–4 quy tắc bắt buộc gọi `get_skill` / `search_knowledge`, và 1 dòng `Skill map` ánh xạ đúng toàn bộ tên file skill đang có trong `skills/`.
2. File `synonyms.yaml` (gồm mục `phrases:` và `tokens:`) liệt kê các từ viết tắt, mã nghiệp vụ hoặc cách gọi tiếng Việt phổ biến của dự án để tăng độ chính xác khi tìm kiếm.
```
