# [Roadmap v0.1] MVP ObServer — Auth, Metrik Inti, Grafik, Docker Read-Only, Alert Telegram & UI Mobile

> Dokumen acuan: `PRD observer.md` (Draft v0.1)  
> Target rilis: **v0.1**  
> Prinsip utama: **Keamanan > Ringan (RAM 4GB) > Data Akurat & Andal > UI Jelas di HP > Kelengkapan Fitur**

---

## Ringkasan Tujuan

Membangun rilis pertama (**v0.1**) **ObServer** untuk monitoring satu server rumahan / laptop bekas (target uji: ASUS X441B) oleh satu admin melalui jaringan **ZeroTier / LAN**, dengan jejak memori sangat ringan, keamanan berlapis sejak hari pertama, dan antarmuka mobile-first (PWA) yang nyaman dibuka dari HP.

### Di Luar Cakupan v0.1
- Kesehatan disk SMART, status baterai/charger, deteksi shutdown tidak wajar (v0.2)
- Cek mount, webhook n8n, TOTP 2FA (v0.3)
- Restart/shutdown server dari dashboard (ditunda)
- Multi-server, multi-user, dan akses internet publik

---

## Checklist Implementasi v0.1

### 1. Fondasi Proyek, Konfigurasi & Database
- [ ] Rapikan struktur folder sesuai PRD (`app/security/`, `app/collector/`, `app/routers/`, `app/alerts/`, `app/static/`, `deploy/`, `tests/security/`, `.github/workflows/`).
- [ ] Buat `app/config.py` untuk membaca dan memvalidasi environment variables saat startup (fail-fast jika konfigurasi sensitif tidak valid).
- [ ] Siapkan `.env.example`, `.gitignore` (pastikan `.env`, DB lokal, dan secret tidak pernah ter-commit), `LICENSE`, dan patok seluruh versi dependensi di `requirements.txt`.
- [ ] Siapkan `app/database.py` menggunakan **SQLite (mode WAL)** dengan tabel v0.1:
  - `metrics` (data mentah per 10–15 detik, retensi 7 hari)
  - `metrics_hourly` (rata-rata per jam, retensi 90 hari)
  - `events` (boot, alert terkirim, retensi 1 tahun)
  - `users` & `sessions` (hanya hash password & sesi aktif)
  - `audit_log` (login dan perubahan pengaturan, retensi 1 tahun)
- [ ] Implementasikan pembersihan otomatis data sesuai masa retensi agar ukuran database terkendali.

### 2. Autentikasi, Otorisasi & Keamanan HTTP (`app/security/`)
- [ ] Implementasikan **setup admin pertama** (`POST /api/setup`): tidak ada password bawaan; hanya aktif jika tabel `users` masih kosong, lalu nonaktif permanen.
- [ ] Implementasikan `POST /api/auth/login` dan `POST /api/auth/logout` menggunakan **Argon2id** (`argon2-cffi`) dengan aturan panjang password minimum.
- [ ] Amankan cookie sesi dengan `HttpOnly`, `Secure` (saat HTTPS), `SameSite=Strict`, dan masa berlaku pendek.
- [ ] Implementasikan **rate limit** dan penguncian bertahap pada endpoint login/setup untuk mencegah brute force.
- [ ] Tambahkan proteksi **CSRF** dan **security headers** ketat (`Content-Security-Policy` tanpa inline script, `X-Content-Type-Options: nosniff`, `frame-ancestors 'none'`, `Referrer-Policy`).
- [ ] Pastikan seluruh endpoint `/api/*` terkunci (mengembalikan `401`) kecuali `GET /api/health` (publik, hanya mengembalikan `ok` tanpa detail sistem) dan `POST /api/setup` (sebelum admin dibuat).
- [ ] Matikan `/docs`, `/redoc`, dan `/openapi.json` di mode produksi serta pastikan pesan error ke klien bersifat generik dan log tidak mencatat password atau token.
- [ ] Catat peristiwa login dan perubahan konfigurasi ke `audit_log`.

### 3. Collector Metrik Inti & Grafik Riwayat
- [ ] Implementasikan collector sistem di `app/collector/system.py` menggunakan `psutil` untuk: **CPU, RAM, swap, disk, jaringan, suhu, dan uptime**.
- [ ] Jalankan background scheduler async bawaan untuk menyimpan metrik berkala (10–15 detik) dan agregasi per jam (`metrics_hourly`).
- [ ] Sediakan endpoint `GET /api/metrics/current`, `GET /api/metrics/history?range=1h|24h|7d`, dan `GET /api/disks` (pemakaian disk; SMART menyusul di v0.2) dengan validasi Pydantic & query terparameter.

### 4. Status Container Docker (Read-Only)
- [ ] Implementasikan `app/collector/docker_stats.py` yang terhubung ke **Docker Engine API melalui `docker-socket-proxy`** (hanya izin read-only untuk daftar & status container — **dilarang** mount `/var/run/docker.sock` langsung ke container aplikasi).
- [ ] Sediakan endpoint `GET /api/containers` untuk menampilkan daftar container dan statusnya.

### 5. Alert Telegram (Koneksi Keluar Saja)
- [ ] Implementasikan aturan alert di `app/alerts/rules.py` untuk memantau ambang batas: **disk, RAM, suhu, dan container mati**.
- [ ] Implementasikan pengirim alert di `app/alerts/telegram.py` menggunakan `httpx` ke Telegram Bot API (**hanya koneksi keluar**, tanpa webhook masuk, token dari env, hanya satu `chat_id` yang diizinkan).
- [ ] Sediakan endpoint `GET /api/events`, `GET /api/settings`, `PUT /api/settings`, dan `POST /api/alerts/test` (termasuk fitur ganti password admin).

### 6. Dashboard Mobile-First (PWA)
- [ ] Bangun frontend ringan dengan **HTML, CSS, JS murni (ES modules)** tanpa build step dan tanpa memuat aset/font/ikon dari CDN pihak ketiga.
- [ ] Unduh dan simpan aset lokal di `app/static/`:
  - `static/vendor/uplot/` untuk grafik riwayat (`uPlot`)
  - `static/icons/` untuk SVG **Lucide** terpilih (tanpa emoji)
  - `static/manifest.json` untuk dukungan PWA
- [ ] Terapkan prinsip UI/UX dari PRD:
  - Lebar acuan mobile `360px`, area sentuh minimal `44px`
  - Tema gelap & terang mengikuti pengaturan sistem, system font stack
  - Bebas "AI slop": warna solid, satu warna aksen, angka besar sebagai fokus + label fungsional, hormati `prefers-reduced-motion`
  - Indikator status selalu menggabungkan **warna + ikon + teks** (`Normal`, `Waspada`, `Kritis`)
- [ ] Implementasikan halaman & navigasi bawah:
  - **Setup awal** (muncul satu kali saat belum ada admin) & **Login**
  - **Ringkasan** (status umum, CPU/RAM/disk/suhu angka besar + sparkline, peringatan aktif)
  - **Metrik** (grafik riwayat `1h`, `24h`, `7d`)
  - **Penyimpanan** (pemakaian disk)
  - **Container** (daftar & status container Docker)
  - **Peristiwa** (riwayat boot & alert terkirim)
  - **Pengaturan** (ambang alert, konfigurasi/uji Telegram, ganti password, logout)

### 7. Containerization, Deployment & Dokumentasi
- [ ] Buat `Dockerfile` dengan Python 3.12 atau 3.13, berjalan sebagai user **non-root**.
- [ ] Buat `deploy/docker-compose.yml` dengan hardening penuh:
  - `read_only: true`, `tmpfs` untuk `/tmp`, `cap_drop: [ALL]`, `no-new-privileges: true`, `mem_limit`, `pids_limit`
  - Bind port **hanya ke IP ZeroTier/LAN** (bukan `0.0.0.0`)
  - Layanan pendamping `docker-socket-proxy` (read-only container)
- [ ] Tambahkan `deploy/Caddyfile.example` untuk opsi HTTPS internal.
- [ ] Lengkapi `README.md` (termasuk **badge statis** v0.1, langkah instalasi `docker compose up -d`) dan `SECURITY.md`.

---

## Kriteria Selesai (Definition of Done)

### Gerbang Keamanan A — CI Otomatis (`.github/workflows/`)
- [ ] Workflow CI berjalan otomatis pada setiap commit/PR untuk:
  - `gitleaks` (deteksi secret)
  - `bandit` (analisis keamanan kode Python)
  - `pip-audit` (kerentanan dependensi)
  - `ruff` (linting)
  - Unit/security tests di `tests/security/` (tes bypass auth, security headers, rate limit, CSRF)

### Gerbang Keamanan B — Checklist Rilis v0.1
- [ ] Scan container image menggunakan `trivy`.
- [ ] Verifikasi semua endpoint terproteksi mengembalikan `401` tanpa login.
- [ ] Verifikasi rate limit dan penguncian bertahap bekerja saat login gagal berulang.
- [ ] Verifikasi response headers lewat `curl -I` (CSP, `X-Content-Type-Options`, `frame-ancestors 'none'`, `Referrer-Policy`).
- [ ] Pindai port dari perangkat lain (memastikan service tidak ter-bind ke `0.0.0.0` / antarmuka publik).
- [ ] Pastikan container berjalan sebagai non-root dan `docker history` bebas dari secret.

### Target Non-Fungsional (Uji di ASUS X441B)
- [ ] Penggunaan RAM saat idle berada di kisaran puluhan MB (di bawah `mem_limit`).
- [ ] Penggunaan CPU saat idle mendekati `0%`.
- [ ] Halaman dashboard termuat cepat di HP tanpa permintaan jaringan eksternal.
