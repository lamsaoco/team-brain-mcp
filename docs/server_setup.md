# Mở kho qua mạng LAN

← [README](../README.md) · Dành cho **người quản trị** · 5 phút

**Mục đích:** một máy Windows mở kho, cả công ty dùng chung qua một link.

**Lợi ích:**
- Đồng nghiệp không phải cài gì, mở link là thấy cách thêm vào ứng dụng AI.
- Sửa kho một chỗ, mọi người thấy ngay.
- Kinh nghiệm mọi người gửi tự về hàng chờ của bạn.

## Prompt cho AI Agent

Làm trên máy sẽ mở kho, nên chọn máy luôn bật. Chép sẵn thư mục kho vào máy đó, sửa đường dẫn cho đúng rồi dán:

```text
Mở kho tri thức ở "D:\TeamBrain" cho mạng LAN bằng team-brain-mcp:
1. Chưa có lệnh `uv` thì cài uv: https://docs.astral.sh/uv/getting-started/installation/
2. Chạy: uv tool install --force https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip
3. Mở một cửa sổ PowerShell riêng, chạy: team-brain-mcp --lan --data-dir "D:\TeamBrain"
4. Cho tôi link hiện ra để gửi đồng nghiệp. Hỏi tôi trước khi sửa tường lửa hoặc đặt tự chạy.
```

## Tự làm

**1. Cài** (một lần). Mở PowerShell, chạy từng lệnh:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
$env:Path = "$HOME\.local\bin;$env:Path"
uv tool install https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip
```

**2. Chạy**, rồi để nguyên cửa sổ. Windows hỏi về tường lửa thì bấm **Allow access**.

```powershell
team-brain-mcp --lan --data-dir "D:\TeamBrain"
```

**3. Gửi link** hiện ra (dạng `http://192.168.1.20:8765`) cho đồng nghiệp. Thử mở từ một máy khác trước. Ở ngoài công ty thì nối VPN rồi dùng đúng link đó.

> Link không có mật khẩu: đừng mở cổng 8765 ra internet.

## Tự chạy khi bật máy (tùy chọn)

Đóng cửa sổ ở bước 2, mở PowerShell bằng **Run as administrator**, dán cả khối:

```powershell
New-NetFirewallRule -DisplayName "team-brain-mcp" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow
$viec     = New-ScheduledTaskAction -Execute (Get-Command team-brain-mcp).Source -Argument '--lan --data-dir "D:\TeamBrain"'
$luc      = New-ScheduledTaskTrigger -AtStartup
$gioihan  = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero)
$taikhoan = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U
Register-ScheduledTask -TaskName "team-brain-mcp" -Action $viec -Trigger $luc -Settings $gioihan -Principal $taikhoan
Start-ScheduledTask "team-brain-mcp"
```

Dừng: `Stop-ScheduledTask "team-brain-mcp"`. Bỏ hẳn: `Unregister-ScheduledTask "team-brain-mcp"`.

## Lên bản mới

Đóng cửa sổ đang chạy (hoặc dừng tác vụ), chạy lệnh dưới rồi mở lại. Đồng nghiệp không phải làm gì.

```powershell
uv tool install --force https://github.com/lamsaoco/team-brain-mcp/archive/refs/heads/main.zip
```

## Sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Máy khác không mở được link | Chạy lệnh `New-NetFirewallRule` ở trên bằng quyền administrator. Từng bấm Cancel khi Windows hỏi thì xóa dòng chặn `team-brain-mcp` hoặc `python` trong Windows Defender Firewall → Inbound Rules |
| Trong công ty được, qua VPN thì không | Nhờ IT cho VPN vào cổng 8765 của máy này |
| Mọi người đột nhiên mất kết nối | Cửa sổ bị đóng, hoặc đang bôi đen chữ làm chương trình tạm dừng: bấm `Enter` trong cửa sổ, hoặc chạy lại |
| Hôm sau link không đúng nữa | IP đã đổi: gửi link theo tên máy `http://TEN-MAY:8765`, hoặc nhờ IT đặt IP cố định |
| `[Errno 10048]` | Chương trình đang chạy sẵn ở cửa sổ khác |
| `No Markdown files found` | Sai đường dẫn: `knowledge_base` phải nằm ngay trong thư mục kho |

**Sức chứa** (đo trên máy để bàn): 8–9 lượt tra mỗi giây, khoảng 100 MB RAM. Đủ cho vài trăm người dùng rải trong ngày.

Tiếp theo: [Quản trị kho](admin_guide.md).
