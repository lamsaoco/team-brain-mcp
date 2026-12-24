# Kiến trúc, SQLite WAL & Cơ chế tối ưu (`indexer.py` & `server.py`)

← [Quay lại README chính](../README.md)

Tài liệu này giải thích cách hoạt động bên trong của `team-brain-mcp` theo **2 hướng tiếp cận** (dành cho cả người dùng nghiệp vụ lẫn lập trình viên), kèm cấu trúc SQLite DB và bảng so sánh thực chiến:

- [1. Cấu trúc SQLite Database (`.cache/team_brain.db`)](#1-cấu-trúc-sqlite-database-cacheteam_braindb)
- [2. Hướng tiếp cận 1: Giải thích trực quan (Dành cho người không chuyên kỹ thuật)](#2-hướng-tiếp-cận-1-giải-thích-trực-quan-dành-cho-người-không-chuyên-kỹ-thuật)
- [3. Hướng tiếp cận 2: Kiến trúc & Cơ chế tối ưu chuyên sâu (Dành cho Kỹ sư / Developer)](#3-hướng-tiếp-cận-2-kiến-trúc--cơ-chế-tối-ưu-chuyên-sâu-dành-cho-kỹ-sư--developer)
- [4. So sánh hiệu quả tối ưu: `team-brain-mcp` vs. Đọc `.md` thường vs. Dùng thẳng MCP PostgreSQL](#4-so-sánh-hiệu-quả-tối-ưu-team-brain-mcp-vs-đọc-md-thường-vs-dùng-thẳng-mcp-postgresql)

---

## 1. Cấu trúc SQLite Database (`.cache/team_brain.db`)

| Bảng | Loại | Vai trò |
|---|---|---|
| `index_state` | Table | Lưu `schema_version`, `data_dir`, `dir_hash`, `updated_at` để quyết định có cần rebuild khi khởi động lại hay không. |
| `metadata` | Table | Thông tin cấp tài liệu (`doc_id`, `category`, `title`, `summary`, `tags`, `raw_content`, `when_to_use`). |
| `skills_fts` | Virtual FTS5 (`unicode61`) | Chỉ mục chọn skill cho `get_skill` (`name`, `title`, `when_to_use`, `keywords`, `summary`). |
| `chunks` | Table | Nội dung từng mục đã tách theo `##`/`###` (`chunk_id`, `doc_id`, `chunk_index`, `heading`, `content`). |
| `chunks_fts` | Virtual FTS5 (`unicode61`) | Chỉ mục tìm kiếm toàn văn trên tiêu đề, heading, tags, nội dung gốc và nội dung không dấu (`content_ascii`). |
| `code_samples` | Table | Các đoạn code block trích xuất từ Markdown (`sample_id`, `chunk_id`, `language`, `heading`, `code`). |
| `code_samples_fts` | Virtual FTS5 (`unicode61`) | Chỉ mục tìm kiếm code mẫu. |
| `edges` | Table | Cạnh đồ thị có hướng (`source`, `target`, `relation_type`: `depends_on`, `related_to`, `mentions`). |

Bạn có thể mở trực tiếp file `.cache/team_brain.db` bằng **DBeaver** hoặc **DB Browser for SQLite** (chế độ `WAL` cho phép đọc song song ngay cả khi MCP server đang chạy).

---

## 2. Hướng tiếp cận 1: Giải thích trực quan (Dành cho người không chuyên kỹ thuật)

### Hình dung nhanh: Mô hình "Thư viện tri thức nội bộ"

Hãy tưởng tượng toàn bộ tài liệu Markdown của team là một **thư viện sách nội bộ**, trong đó hai file code giữ 2 vai trò tách biệt:

- **[`indexer.py`](../src/team_brain_mcp/indexer.py) — Bộ phận biên mục & máy tìm kiếm thông minh:** Chuyên đọc toàn bộ tài liệu, cắt nhỏ thành từng mục dễ tra, đánh số trang, cất riêng các đoạn mã mẫu vào một ngăn riêng, và vẽ sẵn bản đồ xem tài liệu nào liên quan đến tài liệu nào.
- **[`server.py`](../src/team_brain_mcp/server.py) — Người thủ thư trực quầy 24/7:** Đón câu hỏi từ AI Agent, cứ 15 giây lại ngó qua kệ sách một lần xem có tài liệu nào mới sửa không, giữ trật tự khi cả team cùng hỏi một lúc, và bảo vệ sổ mục lục không bị hỏng.

### Luồng hoạt động 4 bước ngoài thực tế

```text
  [1. Bạn lưu / sửa file tài liệu .md]
                  │
                  ▼  (Cứ 15 giây ngầm kiểm tra "dấu vân tay" thư mục)
  [2. Thủ thư (server.py) phát hiện có thay đổi -> nhờ indexer.py cập nhật sổ mục lục]
                  │  (Nếu không có gì đổi -> bỏ qua ngay, không đọc lại từ đầu)
                  ▼
  [3. Bạn hỏi AI: "Quy chuẩn chạy báo cáo chậm xử lý thế nào?"]
                  │  (Thủ thư chuyển câu hỏi cho bộ tìm kiếm)
                  ▼
  [4. Bộ tìm kiếm (indexer.py) chọn đúng vài đoạn sát nhất + gợi ý tài liệu liên quan]
                  └─► AI đọc đúng phần cần thiết -> trả lời nhanh, chuẩn, không bị loãng
```

### Hệ thống tối ưu những gì cho bạn?

#### A. Bên trong bộ biên mục & tìm kiếm (`indexer.py`)

1. **Cắt nhỏ đúng chỗ, không ném cả cuốn sách cho AI:** Thay vì gửi nguyên file dài hàng nghìn dòng khiến AI bị "ngợp" và tốn ngữ cảnh, hệ thống tự chia tài liệu theo từng đề mục lớn/nhỏ. AI chỉ đọc đúng đoạn cần thiết; khi muốn xem rộng hơn mới tự xin đọc thêm 1–2 đoạn ngay trước/sau. Đặc biệt, hệ thống đủ tinh ý để không cắt nhầm các dòng có dấu `#` nằm bên trong đoạn code mẫu.
2. **Hiểu tiếng Việt tự nhiên & từ đồng nghĩa:** Bạn gõ có dấu hay không dấu đều tìm ra. Hệ thống tự lọc bỏ các từ nối thừa (như *"là, của, làm sao, như thế nào..."*) để tập trung vào ý chính, đồng thời tự hiểu các cách gọi tương đương (ví dụ: hỏi *"chạy chậm"* vẫn tìm ra tài liệu tối ưu hiệu năng, hỏi *"file word"* vẫn hiểu là `docx`, hỏi *"chỉ đọc"* vẫn khớp với `readonly`).
3. **Chấm điểm & chọn lọc đa chiều để không bỏ sót ý:** Đoạn nào có tiêu đề khớp trực tiếp với câu hỏi sẽ được ưu tiên cao hơn; những đoạn mở đầu quá ngắn và cụt lủn bị hạ điểm nhẹ để nhường chỗ cho phần hướng dẫn chi tiết; hệ thống cũng giới hạn không lấy quá nhiều đoạn từ cùng một file để AI có góc nhìn đa dạng từ nhiều tài liệu.
4. **Tách riêng tủ "mẫu lệnh/code" & vẽ sẵn bản đồ liên kết:** Các đoạn SQL, XML, Python, PowerShell được tách vào một ngăn tra cứu riêng nên tìm mẫu lệnh rất nhanh. Ngoài ra, mọi liên kết giữa các tài liệu đều được nối sẵn hai chiều để AI dễ dàng lần theo các quy định liên quan mà không bỏ sót bước.

#### B. Bên trong người thủ thư điều phối (`server.py`)

1. **Không làm lại việc thừa — mở lên là dùng ngay:** Hệ thống lưu sẵn sổ mục lục xuống ổ đĩa và ghi nhớ "dấu vân tay" của cả thư mục tài liệu. Nếu không ai thêm hay sửa file, lần sau bật lên hệ thống dùng lại ngay sổ cũ trong tích tắc mà không phải đọc lại toàn bộ kho tài liệu.
2. **Tự cập nhật ngầm, không cần tắt mở lại:** Mỗi 15 giây, có một luồng chạy ngầm kiểm tra xem tài liệu có thay đổi không để tự làm mới sổ mục lục. Nếu gặp sự cố tạm thời (như mạng LAN chập chờn hoặc file đang bị phần mềm khác giữ), hệ thống tự bỏ qua nhẹ nhàng chứ không bị treo hay sập.
3. **Xếp hàng gọn gàng khi cả team cùng dùng chung:** Khi có nhiều người cùng tra cứu trong lúc hệ thống đang cập nhật sổ mục lục, cơ chế khóa lượt đảm bảo mọi người đều đọc dữ liệu trọn vẹn, không bị đọc nhầm bản đang ghi dở. Khi chạy server chung qua mạng LAN, hệ thống chạy ở chế độ không giữ phiên rườm rà nên nhiều máy kết nối cùng lúc vẫn nhẹ và không bị lỗi hết phiên khi khởi động lại server.
4. **An toàn với ổ mạng công ty & thư mục chỉ đọc:** Nếu kho tài liệu đặt trên ổ mạng dùng chung (`\\server\...`) hoặc thư mục bị khóa quyền ghi, hệ thống tự động đặt sổ mục lục về ổ cứng cục bộ trên máy cá nhân để tránh lỗi khóa file hoặc hỏng dữ liệu qua mạng.
5. **Báo lỗi lịch sự kèm gợi ý sửa:** Khi AI gõ nhầm tên tài liệu hoặc tìm chưa ra kết quả, thay vì trả về một lỗi kỹ thuật khó hiểu, hệ thống luôn đính kèm gợi ý bước tiếp theo (như nhắc mở danh mục tổng quát hoặc đổi từ khóa) để AI tự điều chỉnh.

### Bảng cầu nối nhanh sang phần kỹ thuật

| Lợi ích bạn thấy | File phụ trách | Khái niệm kỹ thuật tương ứng ở [Mục 3](#3-hướng-tiếp-cận-2-kiến-trúc--cơ-chế-tối-ưu-chuyên-sâu-dành-cho-kỹ-sư--developer) |
|---|---|---|
| Cắt nhỏ theo mục, giữ nguyên code mẫu | `indexer.py` | `_split_markdown_chunks` + theo dõi cờ `in_fence` + `code_samples_fts` |
| Gõ không dấu / từ đồng nghĩa vẫn ra | `indexer.py` | `normalize_vi`, `VI_STOPWORDS`, `PHRASE_SYNONYMS`, `TOKEN_SYNONYMS` |
| Kết quả đúng trọng tâm, ít bị lặp 1 file | `indexer.py` | BM25 có trọng số + Multi-Signal Reranking + Diversity Capping 2 lượt |
| Lần được tài liệu liên quan hai chiều | `indexer.py` | GraphRAG với SQLite Recursive CTE (`graph_walk`) chống lặp chu trình |
| Khởi động nhanh, không đọc lại nếu file cũ | `server.py` + `indexer.py` | Persistent SQLite `WAL` + kiểm tra `dir_hash` & `SCHEMA_VERSION` |
| Nhiều người dùng LAN cùng lúc, an toàn ổ mạng | `server.py` | `_index_lock`, `stateless_http=True`, `_resolve_db_path()` fallback về `~/.cache` |

---

## 3. Hướng tiếp cận 2: Kiến trúc & Cơ chế tối ưu chuyên sâu (Dành cho Kỹ sư / Developer)

### 3.1. Bộ lập chỉ mục & tìm kiếm ([`src/team_brain_mcp/indexer.py`](../src/team_brain_mcp/indexer.py))

#### Luồng lập chỉ mục (`Indexer.rebuild`) & Luồng tìm kiếm (`search_chunks`)

```text
[A. LUỒNG LẬP CHỈ MỤC NGUYÊN TỬ — Indexer.rebuild(data_dir, dir_hash)]
  Quét sorted(*.md) trong knowledge_base/ & skills/
        │
        ▼
  Dựng _stem_map (chỉ ánh xạ stem duy nhất, trùng tên -> None)
        │
        ▼
  Đọc từng file (utf-8-sig) ─► _parse_frontmatter (cắt BOM + tách YAML meta/body)
        │                      └─► Gộp tags + keywords + aliases -> fts_tags_val
        ▼
  _split_markdown_chunks (theo dõi cờ in_fence để không cắt nhầm # trong code block)
        ├─► Sinh chunks (chunk_id = doc_id#slug, gộp H1 vào overview)
        └─► Trích code_samples (sample_id = chunk_id:codeN, giữ nguyên language)
        │
        ▼
  Thu thập pending_edges (depends_on, related_to, [[wikilinks]])
        └─► Pha 2: _resolve_target() chuẩn hóa sang doc_id đầy đủ (tránh tự nối mình)
        │
        ▼
  1 Transaction duy nhất: DELETE cũ -> INSERT metadata/skills_fts/chunks/chunks_fts/code_samples/edges
        └─► Cập nhật index_state (schema_version="5", dir_hash) ─► commit() ─► PRAGMA wal_checkpoint(TRUNCATE)

[B. LUỒNG TÌM KIẾM & XẾP HẠNG ĐA TÍN HIỆU — Indexer.search_chunks(query, ...)]
  Query ─► _build_query_plan()
        │    ├─ Lọc VI_STOPWORDS (giữ nguyên nếu toàn bộ đều là stopword)
        │    ├─ Tạo bigrams từ các token giữ lại (đã normalize_vi)
        │    ├─ Mở rộng PHRASE_SYNONYMS + TOKEN_SYNONYMS
        │    └─ Escape " -> "" & chỉ gắn wildcard * khi len >= 4 hoặc _is_technical_token
        ▼
  Truy xuất 2 pha trên chunks_fts (candidate_limit = max(safe_limit * 6, 30))
        ├─ Pha 1: MATCH and_query (đủ mọi nhóm khái niệm)
        └─ Pha 2 (nếu thiếu ứng viên): bổ sung từ or_query & khử trùng seen_ids
        │
        ▼
  Chấm điểm lại (Multi-Signal Reranking) trên tập ứng viên
        ├─ Batch query COUNT(*) chunks theo doc_id (tránh N+1 query)
        └─ Tính final_score = BM25 + Heading Boost + Exact Tech + Bigram + Coverage + Stub Penalty
        │
        ▼
  Đa dạng hóa 2 lượt (Diversity Capping): Lượt 1 tối đa 2 chunk/doc & 1/heading ─► Lượt 2 bù từ overflow
```

#### Các kỹ thuật tối ưu chính trong `indexer.py`

| Cơ chế | Chi tiết cài đặt & Lý do tối ưu |
|---|---|
| **Persistent WAL & Fast-Skip Rebuild** | Khởi tạo kết nối SQLite với `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`, `timeout=15.0`, `check_same_thread=False`. Hàm `needs_rebuild(dir_hash)` đối chiếu `schema_version` (`"5"`) và `dir_hash` trong `index_state` để bỏ qua hoàn toàn việc dựng lại chỉ mục khi file `.md` không đổi. Khi tái sử dụng DB có sẵn, `_load_stem_map_from_db()` nạp lại bảng ánh xạ stem trực tiếp từ `metadata`. |
| **Ghi nguyên tử & Checkpoint** | Toàn bộ quá trình xóa bảng cũ và nạp lại các bảng (`metadata`, `skills_fts`, `chunks`, `chunks_fts`, `code_samples`, `code_samples_fts`, `edges`) cùng `index_state` nằm trong **1 transaction duy nhất** (tự động `rollback()` nếu có lỗi). Sau `commit()`, gọi `PRAGMA wal_checkpoint(TRUNCATE)` (trên DB file) để đẩy dữ liệu từ WAL sang file `.db` chính mà không chặn reader. |
| **Tách Chunk bảo vệ Code Fence** | `_split_markdown_chunks` theo dõi trạng thái `in_fence` khi gặp ```` ``` ```` để các dòng comment bắt đầu bằng `#`, `##`, `###` bên trong SQL/Python/Bash không bị cắt nhầm thành section mới. Tiêu đề H1 đầu tiên được gộp vào section mở đầu (`overview`); nếu cùng một file có hai heading trùng slug, hệ thống tự thêm hậu tố `-2`, `-3` để `chunk_id` luôn duy nhất. |
| **Chỉ mục song ngữ & Mở rộng từ khóa** | `normalize_vi()` chuyển `đ`/`Đ` thành `d`, phân rã Unicode `NFD`, loại bỏ dấu thanh (`Mn`) và chuyển chữ thường. Các bảng FTS5 (`unicode61`) lưu song song bản gốc và bản không dấu (`content_ascii`, `heading_ascii`, `title`, `heading`, `tags`). Riêng `keywords` và `aliases` trong frontmatter được ghép thêm vào `chunks_fts.tags` để tăng độ khớp khi search nhưng không làm phình `metadata.tags` khi gọi `list_catalog`. |
| **Lập kế hoạch truy vấn thông minh (`_build_query_plan`)** | Lọc bỏ hư từ tiếng Việt/Anh (`VI_STOPWORDS`); mở rộng đồng nghĩa ở 2 tầng: cụm từ (`PHRASE_SYNONYMS`, vd. `"chi doc"` → `readonly`, `"tu test"` → `selftest/simulator/cte`, `"chay cham"` → `performance/pg_stat_statements/pruning`, `"bo dau"` → `unaccent`) và từ đơn (`TOKEN_SYNONYMS`, vd. `postgres ↔ postgresql`, `ham ↔ function/ufn`, `word ↔ docx`, `excel ↔ xlsx`). Mọi token được thoát dấu `"` → `""` và bọc trích dẫn để truy vấn chứa `.`, `<`, `>`, `*` không gây lỗi cú pháp FTS5. |
| **Kiểm soát Prefix Wildcard (`*`)** | Chỉ gắn `*` cho biến thể có độ dài `>= 4` ký tự hoặc là định danh kỹ thuật (`_is_technical_token`: chứa `_`, dạng `CamelCase`, hoặc bắt đầu bằng `b00–b99`, `vb00–vb99`, `ufn`, `usp`). Âm tiết tiếng Việt ngắn (2–3 ký tự) được giữ nguyên dạng khớp chính xác để tránh bùng nổ kết quả nhiễu. |
| **Trọng số BM25 & Công thức Reranking đa tín hiệu** | SQLite FTS5 tính `bm25(chunks_fts, 0.0, 0.0, 0.0, 2.5, 6.0, 3.0, 4.0, 3.5)` (ưu tiên cao nhất cho `heading = 6.0`, tiếp theo `content = 4.0`, `content_ascii = 3.5`, `tags = 3.0`, `title = 2.5`). Sau đó `search_chunks` tính điểm tổng hợp:<br>`final_score = (bm25_pos + 5.0 * heading_hits + 4.0 * exact_tech_hits + 4.5 * phrase_body_hits + 5.5 * phrase_head_hits) * (0.25 + 0.75 * coverage_ratio) * stub_factor`<br>Trong đó: `bm25_pos = max(0.1, -raw_bm25)`; token ngắn `<= 3` ký tự không phải kỹ thuật phải khớp nguyên từ trong tập token để tính `coverage_ratio`; `exact_tech_hits` thưởng lũy tiến có trần (`1.0 + 0.35 * min(3, max_hits - 1)`, khớp ở heading nhân `2x`); `stub_factor = 0.72` giảm điểm đoạn mở đầu quá ngắn (`< 150` ký tự) của tài liệu nhiều mục. |
| **Chống N+1 & Đa dạng hóa kết quả** | Truy vấn số lượng chunk mỗi tài liệu trong 1 câu SQL `WHERE doc_id IN (...) GROUP BY doc_id`. Khi chọn top-k, lượt 1 chỉ lấy tối đa `2` chunk cho mỗi `doc_id` và `1` lần cho mỗi `heading` (đã chuẩn hóa); các kết quả dư đưa vào `overflow` để bù ở lượt 2 nếu chưa đủ `limit`. |
| **Truy vấn chuyên biệt (`get_chunk`, Code Search, GraphRAG)** | • `get_chunk(..., context=0..3)` dùng composite index `idx_chunks_doc_idx(doc_id, chunk_index)` để kéo các đoạn liền kề `BETWEEN idx - ctx AND idx + ctx` trong O(log N).<br>• `search_code_examples` truy vấn riêng `code_samples_fts` (`bm25` trọng số `heading=5.0, code=3.0, heading_ascii=2.0`), lọc `LOWER(cs.language)` và fallback `AND` → `OR`.<br>• `get_graph_neighbors` dùng **SQLite Recursive CTE (`graph_walk`)** duyệt tối đa `1..4` bước cả chiều đi lẫn chiều về (`referenced_by:<relation_type>`), chống lặp chu trình ngay trong SQL bằng `instr(gw.path, '|' || e_next.next_node || '|') = 0`, gom theo `MIN(gw.hops)` và `LEFT JOIN metadata` (mục tiêu chưa tồn tại gán `category = 'external'`). |

---

### 3.2. Máy chủ điều phối & Đồng bộ ([`src/team_brain_mcp/server.py`](../src/team_brain_mcp/server.py))

#### Luồng vòng đời Server & Xử lý mỗi Tool Call

```text
[A. KHỞI ĐỘNG & VÒNG ĐỜI SERVER — main()]
  Lệnh `init <dir>`? ──► Tạo knowledge_base/ + skills/ mẫu & in JSON cấu hình rồi thoát
        │ (không)
        ▼
  _parse_args() (--transport / --lan / --host / --port / --data-dir / --db-path / --sync-interval)
        │  (nếu có --data-dir -> gọi reset_default_syncer())
        ▼
  _ensure_fresh_index(force=True) ──► Đồng bộ & kiểm tra/dựng SQLite DB trước khi nhận request
        │
        ▼
  _start_background_sync(interval) ─► Tạo daemon thread "team-brain-bg-sync" (tắt nếu <= 0)
        │
        ▼
  mcp.run(...)
   ├─ transport == "stdio"            ─► Giao tiếp stdin/stdout cho IDE cục bộ
   └─ transport == "streamable-http"  ─► HTTP Server (stateless_http=True, tắt DNS rebinding check)
        │
        ▼ (finally khi thoát)
  stop_bg.set() ─► Đánh thức & dừng thread nền ngay lập tức ─► _indexer.close()

[B. LUỒNG PHỤC VỤ TOOL CALL]
  AI Client gọi Tool
   ├─ Nhóm 5 Layout Tools ─► layout_tools.* (hàm thuần, không đụng SQLite/DB)
   └─ Nhóm 7 Knowledge Tools ─► _get_indexer() ─► _ensure_fresh_index(force=False) [dưới _index_lock]
                                   ├─ DataSyncer.sync(force=False) (bỏ qua quét đĩa nếu chưa hết cooldown 5s)
                                   ├─ _resolve_db_path() (chọn local .cache hoặc fallback ~/.cache nếu UNC/RO)
                                   └─ Chỉ gọi rebuild() khi (sync_changed or force) AND needs_rebuild(hash)
                                 ─► Truy vấn Indexer ─► Trả JSON UTF-8 (kèm hint nếu rỗng/không thấy)
```

#### Các cơ chế tối ưu & an toàn vận hành trong `server.py`

| Cơ chế | Chi tiết cài đặt & Lý do tối ưu |
|---|---|
| **Khóa đa luồng & Kiểm tra 2 tầng (`_index_lock` + `_ensure_fresh_index`)** | Toàn bộ thao tác kiểm tra đồng bộ, đóng/mở kết nối DB và rebuild đều nằm trong `with _index_lock:` (`threading.Lock`) để tránh xung đột giữa request MCP đồng thời và luồng sync ngầm.<br>• **Tầng 1 (Cooldown):** `DataSyncer.sync(force=False)` bỏ qua việc quét ổ đĩa nếu chưa vượt quá `KB_SYNC_COOLDOWN` (mặc định `5s`).<br>• **Tầng 2 (Hash & Schema Guard):** Chỉ gọi `_indexer.rebuild()` khi `(sync_changed or force)` **và** `_indexer.needs_rebuild(current_hash)` trả về `True`. Nếu `target_db_str` đổi giữa chừng, kết nối cũ được `close()` gọn trước khi mở mới. |
| **Background Sync chịu lỗi & tắt tức thì (`_start_background_sync`)** | Luồng nền chạy ở chế độ `daemon=True`, dùng `stop_event.wait(interval_seconds)` thay vì `time.sleep` để khi server tắt (`stop_bg.set()`), luồng nền thoát ngay mà không phải chờ hết chu kỳ. Mọi ngoại lệ tạm thời (mạng LAN chập chờn, file đang mở) đều được bắt để tránh làm chết luồng đồng bộ. |
| **Bảo vệ SQLite khỏi ổ mạng SMB/UNC & thư mục Read-only (`_resolve_db_path`)** | Thứ tự chọn nơi lưu SQLite:<br>1. `KB_DB_PATH=":memory:"` → chạy trên RAM.<br>2. `KB_DB_PATH` khác rỗng → dùng đúng đường dẫn cấu hình.<br>3. Thư mục UNC (`\\...` hoặc `//...`) → **luôn ép fallback** về `~/.cache/team-brain-mcp/<md5_12_ky_tu>/team_brain.db` vì SQLite chế độ `WAL` dễ hỏng hoặc khóa file qua giao thức SMB/UNC; đồng thời `_ensure_data_dirs()` bỏ qua việc tự tạo thư mục trên UNC.<br>4. Thư mục local → kiểm tra quyền ghi thực tế bằng file tạm `.write_probe_<pid>` rồi xóa ngay (`_is_dir_writable`); nếu ghi được thì đặt tại `<active_dir>/.cache/team_brain.db`, nếu read-only thì dùng local fallback. |
| **Tối ưu HTTP LAN (`--lan` / `streamable-http`)** | Chạy với `stateless_http=True` để không lưu session state trên RAM (chịu tải tốt nhiều thành viên kết nối song song, không bị lỗi hết hạn phiên khi khởi động lại server). Khi có `TransportSecuritySettings` (`mcp 2.x`), tự động đặt `enable_dns_rebinding_protection=False` để client trong mạng LAN gọi thẳng qua IPv4 nội bộ hoặc `localhost` không bị chặn HTTP 400. |
| **Tương thích ngược MCP SDK** | Ưu tiên import `MCPServer` + `TransportSecuritySettings` của `mcp 2.x`; nếu môi trường cài `mcp 1.x` sẽ tự fallback sang `FastMCP` và tắt cấu hình `transport_security`. |
| **Phản hồi JSON chuẩn hóa cho AI Agent** | Tool trả JSON `ensure_ascii=False` giữ nguyên tiếng Việt có dấu; `search_knowledge` và `list_catalog` trả JSON gọn (không thụt dòng, mỗi kết quả chỉ có `chunk_id`, `heading`, `snippet`). `get_skill` chỉ nạp nguyên skill khi khớp rõ, nếu không thì trả danh sách ứng viên. Khi không tìm thấy kết quả hoặc sai ID, các Knowledge Tools trả thêm trường `hint` gợi ý bước gọi tiếp theo (`list_catalog()`, `search_knowledge()`); `get_related` gọi `resolve_doc_id()` trước nên hỗ trợ cả tên file ngắn (stem). |

---

## 4. So sánh hiệu quả tối ưu: `team-brain-mcp` vs. Đọc `.md` thường vs. Dùng thẳng MCP PostgreSQL

Nhiều người mới dùng thường đặt câu hỏi: *"Sao không cho AI đọc thẳng mấy file `.md` trong thư mục, hoặc bỏ luôn kho tri thức rồi dùng thẳng MCP PostgreSQL query DB ra mà phân tích lại từ đầu?"*. Bảng và phân tích dưới đây chỉ ra sự khác biệt rõ rệt về **tốc độ, chi phí token, độ chính xác nghiệp vụ và tải lên hệ thống**.

### Bảng so sánh trực diện 3 phương án

| Tiêu chí | Bỏ kho tri thức — Dùng thẳng MCP PostgreSQL | Đọc file `.md` thông thường (`read_file` / `grep`) | Dùng `team-brain-mcp` |
|---|---|---|---|
| **Ngữ cảnh nghiệp vụ, quy chuẩn & bẫy lỗi (Why & Gotchas)** | **Không có.** DB chỉ chứa cấu trúc bảng/hàm thô, không giải thích *tại sao* thiết kế vậy, quy trình liên phân hệ hay bẫy lỗi khi nâng cấp. | **Có trong file**, nhưng người/AI phải tự đoán tên file nào cần mở, dễ bỏ sót tài liệu liên quan ở thư mục khác. | **Đầy đủ & có liên kết.** Kho tri thức được phân mục chuẩn và nối mạng 2 chiều qua `get_related` (`[[wikilink]]`, `depends_on`, `related_to`). |
| **Lượng Token & Context Window** | **Rất tốn.** Phải kéo định nghĩa hàng loạt bảng, hàm, cột và dữ liệu mẫu để AI tự suy luận lại từ con số 0. | **Dễ phình context.** Mở nguyên file dài vài trăm–nghìn dòng làm AI loãng chú ý (*lost-in-the-middle*) và nhanh đầy bộ nhớ hội thoại. | **Tiết kiệm tối đa.** Chỉ trả đúng `chunk` + `snippet` liên quan nhất; cần xem thêm mới gọi `get_chunk(..., context=1..3)`. |
| **Tốc độ & Số lượt gọi Tool** | **Chậm (nhiều vòng lặp).** Mỗi phiên chat mới đều phải lặp lại chuỗi truy vấn `information_schema` / `pg_catalog` / `pg_get_functiondef`. | **Trung bình–chậm.** Phải `grep` nhiều lần rồi mở từng file kiểm tra xem có đúng đoạn mình cần không. | **Tức thì (vài mili-giây).** Truy vấn trực tiếp trên chỉ mục SQLite FTS5 (`WAL`) đã chuẩn bị sẵn. |
| **Tìm kiếm tiếng Việt & Từ đồng nghĩa** | **Không hỗ trợ.** Tên bảng/cột trong DB thường là tiếng Anh hoặc mã viết tắt (`b30...`, `ufn_...`), không tìm được theo câu hỏi tiếng Việt. | **Kém linh hoạt.** `grep` chỉ khớp chuỗi chính xác: gõ thiếu dấu, đảo từ hoặc dùng từ đồng nghĩa (vd. *"chỉ đọc"* vs `readonly`) là trượt. | **Tối ưu tiếng Việt.** Chuẩn hóa bỏ dấu (`normalize_vi`), lọc `VI_STOPWORDS`, mở rộng `PHRASE_SYNONYMS` / `TOKEN_SYNONYMS` và xếp hạng đa tín hiệu. |
| **Tra cứu Code mẫu chuẩn** | **Hạn chế.** Phải tự dò code cũ trong `pg_proc` (dễ dính code legacy) và hoàn toàn không có mẫu XML Layout, PowerShell hay quy trình thao tác. | **Thủ công.** Phải đọc lướt cả văn bản xung quanh mới tách được đoạn code mẫu nằm rải rác. | **Tách chỉ mục riêng.** `search_code_examples` tìm thẳng trong `code_samples_fts`, lọc được theo ngôn ngữ (`sql`, `xml`, `python`, `powershell`...). |
| **Dùng chung & Tự cập nhật cho cả team** | **Mất trí nhớ sau mỗi phiên.** Phiên sau hỏi lại câu tương tự vẫn phải dò DB lại từ đầu, không tích lũy được kinh nghiệm cho đồng nghiệp. | **Phân tán.** Mỗi người phải tự copy/clone đủ bộ file về máy và tự nhớ cấu trúc thư mục. | **Đồng bộ tập trung.** Chạy 1 server LAN (`--lan`) hoặc trỏ Shared Folder/Git, luồng nền tự cập nhật mỗi `15s`. |
| **Tải & Rủi ro lên Database thật** | **Có tải không cần thiết.** Nhiều câu dò bảng lớn/nhầm bảng cũ hoặc bảng nháp gây áp lực cho DB dùng chung. | **An toàn (0 tải DB).** Không chạm vào database ở bước tìm hiểu nghiệp vụ. | **An toàn (0 tải DB).** Mọi tra cứu tri thức đều chạy hoàn toàn trên SQLite cache nội bộ. |

### Tối ưu cụ thể khi so với cách đọc file `.md` thông thường

1. **Đọc đúng đoạn cần đọc thay vì "nuốt" cả file dài:** Một file đặc tả phân hệ hoặc quy chuẩn có thể dài 500–2.000 dòng. Nếu dùng `read_file` đọc thẳng, AI tốn hàng nghìn token cho cả những phần không liên quan. `team-brain-mcp` cắt sẵn theo từng mục `##` / `###` và trả trước đoạn trích ngắn (`snippet`) để AI chọn đúng `chunk_id` cần đọc.
2. **Tìm theo "ý nghĩa câu hỏi" thay vì khớp từng chữ cứng nhắc:** Với `grep` thường, tìm `"quy tac bo dau"` sẽ trượt nếu tài liệu viết `"Quy tắc bỏ dấu (unaccent)"`. Trong `indexer.py`, cả câu hỏi lẫn chỉ mục đều được bỏ dấu tiếng Việt, bỏ từ nối thừa (`VI_STOPWORDS`), ghép từ đồng nghĩa và bảo vệ thuật ngữ kỹ thuật.
3. **Xếp hạng đa tín hiệu & chống lặp kết quả:** `search_chunks` kết hợp `BM25` + `Heading Boost` + `Exact Tech` + `Bigram` + `Coverage`, phạt đoạn mở đầu cụt lủn (`stub_factor = 0.72`) và giới hạn tối đa `2` chunk/tài liệu ở lượt chọn đầu.
4. **Không cần nhớ tên file hay tự lần link chéo:** Khi tài liệu này nhắc tới tài liệu khác bằng `[[wikilink]]` hoặc `depends_on` / `related_to`, AI chỉ cần gọi 1 lệnh `get_related` để lấy toàn bộ bản đồ liên kết hai chiều.

### Tối ưu cụ thể khi so với việc bỏ kho tri thức, dùng thẳng MCP PostgreSQL

1. **Database chỉ cho biết *"cái gì đang có"*, không cho biết *"tại sao & quy chuẩn là gì"*:** Các sơ đồ luồng nghiệp vụ đầu-cuối, lý do thiết kế phân vùng, cấu trúc thẻ XML giao diện, quy tắc đóng gói nâng cấp hay danh sách bẫy lỗi (`gotchas`) không nằm trong `pg_tables`.
2. **Tránh tình trạng "mất trí nhớ" lặp đi lặp lại ở mọi câu hỏi:** Không phải tốn 5–15 lượt gọi SQL thăm dò ở mỗi phiên chat mới.
3. **Giảm nguy cơ suy luận nhầm trên hệ thống nhiều bảng na ná nhau:** Tránh chọn nhầm bảng legacy/nháp hay hiểu sai cột cờ trạng thái.
4. **Giảm tải cho máy chủ PostgreSQL dùng chung:** Tách pha tìm hiểu nghiệp vụ khỏi DB thật.

### Mô hình phối hợp tối ưu nhất: `team-brain-mcp` + `MCP PostgreSQL`

```text
  [Câu hỏi / Yêu cầu nghiệp vụ mới]
                │
                ▼
  1. ĐỊNH VỊ BẰNG team-brain-mcp (0 tải DB, tốn vài mili-giây)
     └─► search_knowledge / get_chunk / get_related -> biết ngay đúng bảng, đúng hàm, đúng bẫy lỗi
                │
                ▼
  2. KIỂM CHỨNG BẰNG MCP PostgreSQL (1–2 câu SQL trúng đích, không dò mù)
     └─► Query đối chiếu dữ liệu thực tế hoặc chạy thử CTE giả lập trên DB sống
                │
                ▼
  3. TÍCH LŨY NGƯỢC VÀO KHO TRI THỨC (knowledge_base/*.md)
     └─► Ghi lại phát hiện mới -> background sync tự lập chỉ mục sau 15s cho cả team dùng chung
```
