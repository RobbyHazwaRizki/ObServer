# ObServer

![Version](https://img.shields.io/badge/version-v0.3-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Dashboard monitoring homelab / server pribadi yang ringan, aman (*security-first*), dan nyaman diakses dari laptop maupun HP (**Mobile-First PWA**).

---

## Fitur Utama (v0.1 – v0.3)

- **Keamanan Berlapis**:
  - Setup admin satu kali (`POST /api/setup`), tanpa password default.
  - Hashing **Argon2id**, cookie sesi `HttpOnly` + `SameSite=Strict`, proteksi **CSRF**, rate-limit & lockout bertahap, serta **TOTP 2FA** (`pyotp`).
  - Container berjalan non-root (`UID 10001`), `read_only: true`, `cap_drop: [ALL]`, tanpa akses langsung ke `/var/run/docker.sock` (melalui `docker-socket-proxy` read-only) dan tanpa akses raw disk.
- **Metrik & Penyimpanan**:
  - Pemantauan `CPU`, `RAM`, `Swap`, `Disk`, `Suhu`, `Uptime`, dan status **Baterai / Charger** (untuk laptop bekas).
  - Riwayat metrik `1h`, `24h`, `7d` tersimpan di SQLite (mode WAL) dengan pembersihan otomatis sesuai retensi.
  - Kesehatan disk **SMART** via `host-helper` dan pengecekan **Mount** (`MONITORED_MOUNTS`).
  - Deteksi **unclean shutdown** saat server kembali menyala.
- **Container & Alert**:
  - Daftar & status container Docker secara read-only.
  - Notifikasi keluar ke **Telegram Bot** dan **Webhook n8n**.
- **Mobile-First PWA**:
  - Antarmuka HTML/CSS/JS murni tanpa CDN eksternal, 5 tab navigasi bawah, serta dukungan tema gelap/terang otomatis.

---

## 1. Prasyarat di Server

- Sistem operasi Linux (Ubuntu / Debian)
- **Docker Engine** & **Docker Compose v2** (`docker compose version`)
- *(Opsional untuk akses dari luar rumah)* **ZeroTier** terpasang di server, laptop, dan HP
- *(Opsional untuk alert)* **Bot Telegram** dari `@BotFather`

---

## 2. Langkah Instalasi di Server

### A. Clone Repository
```bash
git clone https://github.com/RobbyHazwaRizki/ObServer.git
cd ObServer
```

### B. Buat & Konfigurasi `.env`
```bash
cp .env.example .env
openssl rand -hex 32
```
Salin string acak hasil `openssl rand -hex 32`, lalu edit `.env` (`nano .env`):
```env
APP_ENV=production

# IP ZeroTier (akses luar rumah) dan IP LAN server (akses Wi-Fi rumah)
# Jangan gunakan 0.0.0.0
BIND_HOST=10.147.x.x
BIND_HOST_LAN=192.168.1.x
BIND_PORT=8080

# WAJIB diisi minimal 32 karakter (tempel hasil openssl rand -hex 32)
SESSION_SECRET=isi_dengan_string_acak_minimal_32_karakter

# Set false jika masih mengakses lewat http://, ubah ke true jika memakai HTTPS (Caddy)
SECURE_COOKIES=false

DB_PATH=/data/observer.db
DOCKER_PROXY_URL=http://docker-socket-proxy:2375

# Opsional: Alert Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Opsional: Path mount yang ingin dipantau (pisahkan dengan koma)
MONITORED_MOUNTS=
```
> **Catatan:** Jika Anda tidak menggunakan ZeroTier dan hanya memakai satu IP (misal LAN saja), isi `BIND_HOST` dengan IP LAN dan biarkan `BIND_HOST_LAN=127.0.0.1` agar tidak bentrok port.

### C. Pasang `host-helper` (SMART Disk & Deteksi Shutdown)
```bash
sudo apt-get update && sudo apt-get install -y smartmontools
sudo mkdir -p /usr/local/lib/observer-helper /var/lib/observer-helper
sudo cp host-helper/smart-report.sh host-helper/boot-report.sh /usr/local/lib/observer-helper/
sudo chmod +x /usr/local/lib/observer-helper/*.sh
sudo cp host-helper/observer-helper.service host-helper/observer-helper.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now observer-helper.service observer-helper.timer
```

### D. Siapkan Folder Data SQLite
Container berjalan sebagai user non-root dengan UID/GID `10001`:
```bash
mkdir -p deploy/data
sudo chown -R 10001:10001 deploy/data
```

### E. Build & Jalankan Container
> **Penting:** Sertakan `--env-file .env` agar variabel `BIND_HOST`, `BIND_HOST_LAN`, dan `BIND_PORT` terbaca oleh Docker Compose.
```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
```
Pastikan kedua container berjalan (`Up`) dan port ter-bind ke IP yang benar:
```bash
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

---

## 3. Setup Admin & Notifikasi Telegram

1. Buka browser di laptop atau HP lalu akses `http://<IP_SERVER>:<BIND_PORT>/`.
2. Pada halaman **Setup Admin Pertama**, buat username dan password (minimal 12 karakter). Setelah berhasil, halaman setup akan terkunci permanen.
3. **Untuk mengaktifkan Alert Telegram**:
   - Buat bot baru melalui `@BotFather` di Telegram untuk mendapatkan `TELEGRAM_BOT_TOKEN`.
   - Buka chat bot Anda di Telegram lalu kirim pesan **`/start`**.
   - Ambil `TELEGRAM_CHAT_ID` Anda dari API Telegram:
     ```bash
     docker exec observer python -c "import os, httpx; print(httpx.get(f'https://api.telegram.org/bot{os.getenv(\"TELEGRAM_BOT_TOKEN\")}/getUpdates').json())"
     ```
   - Masukkan angka `"chat": {"id": ...}` ke `TELEGRAM_CHAT_ID=` di `.env`, lalu restart container:
     ```bash
     docker compose --env-file .env -f deploy/docker-compose.yml up -d --force-recreate observer
     ```
   - Login ke dashboard -> buka tab **Pengaturan** -> klik **Uji Alert Telegram**.

---

## 4. Monitoring dari Laptop & Mobile (PWA)

- **Dari jaringan rumah (LAN)**: buka `http://<BIND_HOST_LAN>:<BIND_PORT>/`.
- **Dari luar rumah (ZeroTier)**: pasang aplikasi **ZeroTier One** di laptop/HP, gabung ke Network ID yang sama dengan server, lalu buka `http://<BIND_HOST>:<BIND_PORT>/`.
- **Pasang sebagai Aplikasi di HP**:
  - **Android (Chrome)**: buka menu `⋮` -> **Add to Home screen / Instal aplikasi**.
  - **iOS (Safari)**: ketuk ikon **Share** -> **Add to Home Screen**.

---

## 5. Opsional: Mengaktifkan HTTPS dengan Caddy

Jika ingin mengakses melalui `https://` dan mengaktifkan `SECURE_COOKIES=true`, pasang [Caddy](https://caddyserver.com/) di server menggunakan contoh konfigurasi pada [deploy/Caddyfile.example](./deploy/Caddyfile.example), lalu ubah `SECURE_COOKIES=true` di `.env` dan restart container.

---

## Keamanan & Lisensi

- Kebijakan keamanan dan pelaporan kerentanan tersedia di [SECURITY.md](./SECURITY.md) dan [docs/THREAT-MODEL.md](./docs/THREAT-MODEL.md).
- Dirilis di bawah lisensi [MIT](./LICENSE).
