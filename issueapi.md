# [Setup Awal] Kekurangan Setup API, Docker, Environment & Prasyarat Instalasi Awal ObServer

> Dokumen acuan: [PRD observer.md](./PRD%20observer.md) & [issue1.md](./issue1.md)  
> Target: **Instalasi awal v0.1** (satu server / homelab, akses via ZeroTier atau LAN)

---

## Ringkasan Kondisi Saat Ini (Gap Analisis)

Berdasarkan isi repositori saat ini, fondasi proyek baru berupa prototipe minimal:
- `app/main.py` baru memiliki endpoint `GET /` dan `GET /api/metrics/current` (belum ada `/api/health`, `/api/setup`, autentikasi, maupun pembatasan `/docs`).
- `requirements.txt` baru memuat dependensi dasar (`fastapi`, `uvicorn`, `psutil`, `pydantic`, `python-dotenv`, `PyYAML`).
- Belum tersedia file konfigurasi & instalasi awal: `.gitignore`, `.env.example`, `.dockerignore`, `Dockerfile`, `deploy/docker-compose.yml`, `deploy/Caddyfile.example`, `app/config.py`, dan `app/database.py`.

Issue ini berfokus pada **daftar setup yang masih kurang** agar ObServer dapat di-build, dikonfigurasi, dan dijalankan dengan aman pada instalasi awal (`docker compose up -d`).

---

## 1. Prasyarat Host / Server (Sebelum Instalasi)

- [ ] **Docker Engine & Docker Compose v2** terpasang di server host (misal Debian/Ubuntu pada ASUS X441B / CasaOS).
- [ ] **Jaringan ZeroTier / LAN** sudah aktif dan IP statis antarmuka diketahui (digunakan untuk `BIND_HOST`, **bukan** `0.0.0.0`).
- [ ] **Direktori data SQLite** di host disiapkan dengan kepemilikan UID/GID yang sesuai dengan user non-root di container agar container bisa menulis database SQLite (mode WAL).
- [ ] **Telegram Bot** disiapkan (opsional saat start pertama, wajib untuk fitur alert):
  - Buat bot baru melalui `@BotFather` untuk mendapatkan `TELEGRAM_BOT_TOKEN`.
  - Catat satu `TELEGRAM_CHAT_ID` tujuan yang diizinkan menerima alert.

---

## 2. File Keamanan Repo & Environment (`.gitignore`, `.env.example`, `app/config.py`)

- [ ] Buat `.gitignore` di root repo agar file sensitif dan artefak lokal tidak pernah ter-commit:
  - `.env`, `.env.*` (kecuali `.env.example`)
  - `.venv/`, `__pycache__/`, `*.pyc`
  - `*.db`, `*.db-wal`, `*.db-shm`, `data/`
- [ ] Buat `.env.example` berisi seluruh variabel yang dibutuhkan saat instalasi awal:
  - `APP_ENV=production` (untuk menonaktifkan `/docs`, `/redoc`, `/openapi.json`)
  - `BIND_HOST=<IP_ZEROTIER_ATAU_LAN>` (default aman: `127.0.0.1`, bukan `0.0.0.0`)
  - `BIND_PORT=8080`
  - `SESSION_SECRET=<random-hex-min-32-bytes>` (wajib diisi, tidak ada nilai default lemah)
  - `SECURE_COOKIES=true` (atau `false` jika belum memakai HTTPS/Caddy di LAN)
  - `DB_PATH=/data/observer.db`
  - `DOCKER_PROXY_URL=http://docker-socket-proxy:2375`
  - `TELEGRAM_BOT_TOKEN=` (opsional di awal, di-load dari env)
  - `TELEGRAM_CHAT_ID=` (hanya satu chat ID yang diizinkan)
  - `METRICS_INTERVAL_SECONDS=15`
- [ ] Buat `app/config.py` dengan validasi Pydantic / startup check (**fail-fast**):
  - Tolak startup jika `SESSION_SECRET` kosong atau terlalu pendek di mode produksi.
  - Validasi tipe `BIND_PORT`, `METRICS_INTERVAL_SECONDS`, serta format `DOCKER_PROXY_URL`.

---

## 3. Setup Dependensi Python (`requirements.txt`)

- [ ] Lengkapi `requirements.txt` dengan paket inti yang masih kurang (semua versi **dipatok/pinned**):
  - `argon2-cffi` — hashing password admin (Argon2id)
  - `httpx` — client HTTP keluar untuk Telegram Bot API (dan/atau komunikasi ke Docker socket proxy)
  - `docker` — Docker SDK for Python (jika memakai SDK melalui `DOCKER_HOST=tcp://docker-socket-proxy:2375`)
- [ ] Siapkan daftar dependensi dev/keamanan terpisah (`requirements-dev.txt`) agar image produksi tetap ramping:
  - `pytest`, `httpx` (test client), `ruff`, `bandit`, `pip-audit`.

---

## 4. Setup Docker & Docker Engine API Read-Only (`Dockerfile`, `deploy/docker-compose.yml`)

- [ ] Buat `.dockerignore` agar `.git`, `.venv`, `.env`, `*.db`, dan `__pycache__` tidak masuk ke Docker build context.
- [ ] Buat `Dockerfile`:
  - Base image Python `3.12-slim` atau `3.13-slim`.
  - Buat user/group **non-root** (misal `observer` dengan UID/GID tetap, contoh `10001`).
  - Install hanya dependensi runtime dari `requirements.txt`.
  - Jalankan uvicorn melalui `python -m uvicorn app.main:app --host 0.0.0.0 --port 8080` (di dalam container, sedangkan port host di-bind hanya ke `BIND_HOST`).
- [ ] Buat `deploy/docker-compose.yml` dengan dua layanan dan network terisolasi:
  - **Service `docker-socket-proxy`** (misal image `tecnativa/docker-socket-proxy` versi pinned):
    - Mount `/var/run/docker.sock:/var/run/docker.sock:ro`.
    - Aktifkan hanya izin read-only yang dibutuhkan untuk daftar & status container (`CONTAINERS=1`, `INFO=1`; matikan `POST=0`, `EXEC=0`, `VOLUMES=0`, `IMAGES=0`, `NETWORKS=0`, `AUTH=0`, dll).
    - Hanya terhubung ke network internal (`internal: true`), **tanpa** expose port ke host.
  - **Service `observer`**:
    - **Dilarang** me-mount `/var/run/docker.sock` langsung ke container ini.
    - Hardening penuh sesuai PRD:
      - `read_only: true`
      - `tmpfs: ["/tmp"]`
      - `cap_drop: [ALL]`
      - `security_opt: ["no-new-privileges:true"]`
      - `mem_limit` (misal `128m` atau sesuai target hemat RAM 4GB) & `pids_limit`
    - Volume data persisten untuk SQLite (`./data:/data`).
    - Bind port hanya ke IP ZeroTier/LAN: `"${BIND_HOST:-127.0.0.1}:${BIND_PORT:-8080}:8080"`.
    - `depends_on` ke `docker-socket-proxy`.
- [ ] Buat `app/collector/docker_stats.py`:
  - Koneksi ke Docker Engine API melalui `DOCKER_PROXY_URL` (timeout singkat, error handling aman jika proxy belum siap tanpa membocorkan detail internal).
  - Endpoint `GET /api/containers` hanya membaca daftar container, nama, image, dan status (`running`, `exited`, dll).
- [ ] Tambahkan `deploy/Caddyfile.example` untuk opsi reverse proxy HTTPS internal di jaringan ZeroTier/LAN (dibutuhkan jika ingin mengaktifkan cookie `Secure=true` penuh).

---

## 5. Setup API Internal, Database & Autentikasi Awal

- [ ] **Inisialisasi SQLite WAL (`app/database.py`)**:
  - Otomatis membuat tabel saat startup pertama kali (`users`, `sessions`, `metrics`, `metrics_hourly`, `events`, `audit_log`, `settings`) dan mengaktifkan `PRAGMA journal_mode=WAL;`.
- [ ] **Health Check & Mode Produksi (`app/main.py`)**:
  - Tambahkan `GET /api/health` (publik, hanya mengembalikan `{"status": "ok"}` tanpa informasi versi/OS/host).
  - Matikan `/docs`, `/redoc`, dan `/openapi.json` saat `APP_ENV=production`.
  - Pasang security headers middleware (`CSP`, `X-Content-Type-Options: nosniff`, `frame-ancestors 'none'`, `Referrer-Policy`).
- [ ] **API Setup Admin Pertama & Auth (`app/routers/` & `app/security/`)**:
  - `GET /api/setup/status` atau mekanisme pengecekan apakah admin sudah ada (hanya mengembalikan status boolean `needs_setup`, tanpa data sensitif).
  - `POST /api/setup` — membuat akun admin pertama dengan password Argon2id + validasi panjang minimum; **otomatis nonaktif permanen (`403`/`404`)** jika tabel `users` sudah terisi.
  - `POST /api/auth/login` & `POST /api/auth/logout` — dengan rate limit, penguncian bertahap, cookie sesi `HttpOnly` + `SameSite=Strict`, dan token CSRF.
  - Kunci seluruh endpoint `/api/*` lainnya agar mengembalikan `401` jika belum login.

---

## 6. Setup API Eksternal Telegram (Alert Keluar)

- [ ] Buat `app/alerts/telegram.py` menggunakan `httpx.AsyncClient`:
  - Hanya melakukan **koneksi keluar** (`POST https://api.telegram.org/bot<token>/sendMessage`), tanpa webhook masuk.
  - Token dibaca dari environment (`TELEGRAM_BOT_TOKEN`), dan tujuan dikunci ke satu `TELEGRAM_CHAT_ID`.
  - Jangan pernah mencatat token bot ke log aplikasi maupun pesan error API.
- [ ] Sediakan endpoint `POST /api/alerts/test` (wajib login + CSRF) untuk memverifikasi konektivitas token & `chat_id` setelah instalasi awal selesai.

---

## 7. Urutan Verifikasi Instalasi Awal (Smoke Test)

Setelah seluruh item di atas selesai diimplementasikan:

1. Salin `.env.example` menjadi `.env` dan isi `BIND_HOST` (IP ZeroTier/LAN), `SESSION_SECRET`, serta token Telegram (opsional).
2. Jalankan `docker compose -f deploy/docker-compose.yml up -d --build`.
3. Cek `GET http://<BIND_HOST>:<BIND_PORT>/api/health` -> harus mengembalikan `{"status":"ok"}`.
4. Cek `GET http://<BIND_HOST>:<BIND_PORT>/docs` -> harus `404` di mode produksi.
5. Cek `GET http://<BIND_HOST>:<BIND_PORT>/api/metrics/current` dan `/api/containers` tanpa login -> harus `401`.
6. Lakukan setup admin pertama lewat halaman Setup / `POST /api/setup`, lalu pastikan pemanggilan `POST /api/setup` kedua ditolak.
7. Login, buka halaman Container untuk memastikan koneksi ke `docker-socket-proxy` berjalan, dan uji kirim alert lewat `POST /api/alerts/test`.
