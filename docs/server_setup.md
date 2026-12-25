# Cài trên máy chủ dùng chung (Windows, trong mạng LAN)

Dành cho người quản trị. Máy chủ không có đăng nhập: chỉ mở trong mạng nội bộ, không mở cổng ra internet.

## 1. Chép kho tri thức

Chép vào một thư mục trên máy chủ, ví dụ `D:\TeamBrain`:

- `knowledge_base\`, `skills\`
- `INSTRUCTIONS.md`, `synonyms.yaml` (nếu có)
- `layouts_xml\` (nếu có; thiếu thì các công cụ layout bị ẩn)

Không chép `.cache\`; máy chủ tự tạo. Từ đây bản trên máy chủ là **bản gốc duy nhất**, chỉ người quản trị có quyền ghi.

## 2. Cài và chạy thử (PowerShell)

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # cài uv, sau đó mở lại PowerShell
uv tool install https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip
& "$env:USERPROFILE\.local\bin\team-brain-mcp.exe" --lan --port 8765 --data-dir "D:\TeamBrain"
```

Cửa sổ in ra link và đoạn JSON cho đồng nghiệp. Nếu máy chủ có nhiều card mạng, kiểm lại IP trong link. Nên đặt IP tĩnh hoặc dùng tên máy. Bấm `Ctrl+C` để dừng.

## 3. Mở cổng và tự chạy khi máy chủ khởi động (PowerShell quyền Administrator)

```powershell
New-NetFirewallRule -DisplayName "team-brain-mcp" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow -Profile Domain,Private

$action    = New-ScheduledTaskAction -Execute "$env:USERPROFILE\.local\bin\team-brain-mcp.exe" -Argument '--lan --port 8765 --data-dir "D:\TeamBrain"'
$trigger   = New-ScheduledTaskTrigger -AtStartup
$settings  = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U
Register-ScheduledTask -TaskName "team-brain-mcp" -Action $action -Trigger $trigger -Settings $settings -Principal $principal
Start-ScheduledTask -TaskName "team-brain-mcp"
```

`ExecutionTimeLimit` bằng 0 là bắt buộc: mặc định Windows tắt tác vụ sau 3 ngày. Dùng đúng tài khoản đã cài ở bước 2.

## 4. Gửi cho đồng nghiệp

Gửi [client_setup.md](client_setup.md), đã thay `<SERVER>`. Mỗi người chọn một cách:

- **Dán link:** không phải cài gì. Ở ngoài công ty thì nối VPN như khi mở wiki nội bộ; link giữ nguyên, nối xong tải lại MCP.
- **Cài trên máy** (người hay đi khách hàng): bạn đóng gói kho thành một file rồi tự gửi. Máy chủ không cho tải kho.

```powershell
& "$env:USERPROFILE\.local\bin\team-brain-mcp.exe" pack --data-dir "D:\TeamBrain" --out "D:\GoiKho" --send-to http://<SERVER>:8765
```

- `--send-to` ghi sẵn địa chỉ máy chủ vào gói, để đề xuất của người cài trên máy tự gửi về khi họ vào được mạng công ty hoặc VPN.
- `--no-layouts` bỏ mẫu layout: file còn khoảng 1 MB thay vì 10 MB, hợp với người không viết layout.
- File chứa toàn bộ kho: chỉ gửi cho người được phép, qua kênh nội bộ.
- Kho có thay đổi đáng kể thì đóng gói và gửi lại; người nhận chạy lại đúng lệnh cũ.

## 5. Người quản trị duyệt đề xuất

Trên máy mình, cấu hình bản `stdio` với `--admin` và `--data-dir "\\<máy chủ>\TeamBrain"`. Dùng đường dẫn `\\máy chủ\...`, **không** dùng ổ ánh xạ (`Z:\`): hai máy cùng ghi một file chỉ mục qua mạng có thể làm hỏng chỉ mục.

## 6. Bảo trì

- **Sửa tài liệu:** sửa thẳng trong `D:\TeamBrain`, máy chủ tự nhận sau khoảng 15 giây.
- **Lên bản mới:** `Stop-ScheduledTask team-brain-mcp`, chạy lại lệnh `uv tool install --force ...` ở bước 2, rồi `Start-ScheduledTask team-brain-mcp`.
- **Sao lưu:** đưa `D:\TeamBrain` (trừ `.cache\`) vào lịch sao lưu của máy chủ; các thư mục này không có trên GitHub.
