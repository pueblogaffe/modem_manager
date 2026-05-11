# Modem Manager - Telegram Bot

Bot Telegram quản lý thiết bị trong mạng nội bộ. Cho phép chặn/mở chặn truy cập internet của thiết bị thông qua địa chỉ MAC.

## Tính năng

- **Quét thiết bị** - Xem danh sách thiết bị đang kết nối mạng
- **Chặn thiết bị** - Block truy cập internet bằng MAC address (iptables)
- **Mở chặn** - Unblock thiết bị đã bị chặn
- **Đặt tên** - Gán tên thân thiện cho từng thiết bị
- **Nút bấm nhanh** - Inline buttons để block/unblock nhanh
- **Bảo mật** - Chỉ user được phép mới điều khiển được bot
- **Tự khôi phục** - Khôi phục rules khi bot khởi động lại

## Yêu cầu

- Python 3.10+
- Linux (cần `iptables` và `ip` command)
- Quyền root/sudo (để thao tác iptables)
- Kết nối internet (cho Telegram API)

## Cài đặt

### 1. Clone repository

```bash
git clone https://github.com/pueblogaffe/modem_manager.git
cd modem_manager
```

### 2. Tạo virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Cài dependencies

```bash
pip install -r requirements.txt
```

### 4. Cấu hình

```bash
cp .env.example .env
nano .env
```

Điền thông tin:
- `BOT_TOKEN` - Lấy từ [@BotFather](https://t.me/BotFather) trên Telegram
- `AUTHORIZED_USERS` - ID Telegram của bạn (lấy từ [@userinfobot](https://t.me/userinfobot))
- `NETWORK_INTERFACE` - Interface mạng (vd: `br-lan`, `eth0`, `wlan0`)

### 5. Chạy bot

```bash
sudo python3 bot.py
```

> **Lưu ý:** Cần chạy với quyền root để thao tác iptables.

## Lệnh Bot

| Lệnh | Mô tả |
|-------|--------|
| `/start` | Hiển thị menu chính |
| `/devices` | Liệt kê thiết bị đang kết nối |
| `/blocked` | Xem danh sách thiết bị bị chặn |
| `/block [MAC]` | Chặn thiết bị theo MAC |
| `/unblock [MAC]` | Mở chặn thiết bị |
| `/setname MAC Tên` | Đặt tên cho thiết bị |
| `/help` | Trợ giúp |

## Ví dụ sử dụng

```
/block AA:BB:CC:DD:EE:FF
/unblock AA:BB:CC:DD:EE:FF
/setname AA:BB:CC:DD:EE:FF Điện thoại con
```

## Triển khai trên OpenWrt/Router

### Chạy như service (systemd)

Tạo file `/etc/systemd/system/modem-manager.service`:

```ini
[Unit]
Description=Modem Manager Telegram Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/modem_manager
ExecStart=/opt/modem_manager/venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable modem-manager
sudo systemctl start modem-manager
```

## Cấu trúc project

```
modem_manager/
├── bot.py              # Bot chính - xử lý commands & callbacks
├── device_manager.py   # Quản lý thiết bị - iptables & ARP
├── config.py           # Cấu hình từ .env
├── requirements.txt    # Python dependencies
├── .env.example        # Template cấu hình
├── .gitignore          # Git ignore rules
└── README.md           # Tài liệu này
```

## Cách hoạt động

1. Bot sử dụng `ip neigh show` để quét các thiết bị đang kết nối mạng
2. Khi chặn, bot thêm rules vào `iptables`:
   - `FORWARD` chain: chặn thiết bị truy cập internet
   - `INPUT` chain: chặn thiết bị truy cập router
3. Thông tin thiết bị được lưu trong `devices.json`
4. Khi khởi động, bot tự động khôi phục các rules đã lưu

## Bảo mật

- Chỉ user có ID trong `AUTHORIZED_USERS` mới dùng được bot
- Bot hiển thị user ID khi có người không phận sự truy cập
- Không lưu token trong source code (dùng .env)
