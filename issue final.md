# [Issue Final] Audit Keamanan & Finalisasi Kesiapan Rilis ObServer (v0.1 – v0.3)

> Dokumen acuan: [PRD observer.md](./PRD%20observer.md) & [docs/SECURITY-CHECKLIST.md](./docs/SECURITY-CHECKLIST.md)  
> Tujuan: Memastikan keamanan aplikasi siap sebelum instalasi di server pribadi dan mencatat sisa item finalisasi terhadap PRD.

---

## 1. Hasil Audit Keamanan Kode Saat Ini

### Aspek Keamanan yang Sudah Terpenuhi
- **Autentikasi & Sesi**: Tidak ada password default; `/api/setup` terkunci permanen (`403`) setelah admin dibuat; hashing **Argon2id** (`argon2-cffi`); cookie sesi `HttpOnly`, `SameSite=Strict`, `Secure` (saat HTTPS); token sesi disimpan sebagai HMAC-SHA256; proteksi **CSRF** (`X-CSRF-Token`) pada seluruh aksi mutasi; **TOTP 2FA** (`pyotp`) dengan secret terenkripsi.
- **Rate Limit & Brute Force**: Penguncian bertahap pada `/api/auth/login` dan `/api/auth/verify-2fa`.
- **Proteksi Endpoint & Informasi**: Seluruh `/api/*` terkunci (`401`) kecuali `GET /api/health` (`{"status":"ok"}`) dan `/api/setup`; `/docs`, `/redoc`, `/openapi.json` nonaktif saat `APP_ENV=production`; error ke klien generik tanpa membocorkan token Telegram/webhook.
- **Hardening Container & Host**: User non-root (`observer`, UID `10001`), `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, `mem_limit: 128m`, `pids_limit: 64`, bind port ke `BIND_HOST` (bukan `0.0.0.0`), tanpa mount `docker.sock` langsung (melalui `tecnativa/docker-socket-proxy` read-only), dan tanpa akses raw disk (melalui `host-helper` JSON read-only).
- **Kueri SQL & XSS**: Seluruh query SQL memakai parameter terikat (`?`), migrasi skema memakai string SQL literal, dan frontend memakai `escapeHtml()` sebelum menulis ke DOM.

### Temuan Keamanan Minor yang Perlu Dirapikan (Pre-Install / Pre-Release)
- [ ] **Inline `style="..."` pada checkbox Webhook di `app/static/js/app.js`**:
  - Elemen `<input id="webhook_enabled" style="...">` melanggar CSP `default-src 'self'`. Pindahkan styling ke class CSS di `app/static/css/style.css`.
- [ ] **Perketat CSP di `app/main.py`**:
  - Tambahkan `object-src 'none'; form-action 'self'` pada header `Content-Security-Policy`.
- [ ] **Pencabutan sesi lain saat ganti password (`app/routers/settings.py`)**:
  - Pada `POST /api/settings/password`, hapus sesi lain milik user (kecuali sesi aktif saat ini) agar sesi lama yang mungkin bocor otomatis tidak berlaku.
- [ ] **Proteksi race-condition & rate-limit pada `POST /api/setup` (`app/routers/setup.py`)**:
  - Gunakan transaksi `BEGIN IMMEDIATE` saat cek & insert admin pertama serta terapkan `check_rate_limit(client_ip)` pada endpoint setup.

---

## 2. Status Kesesuaian Terhadap PRD (`PRD observer.md`)

### Fitur Fungsional (v0.1, v0.2, v0.3)
- **v0.1**: Setup admin, auth, metrik CPU/RAM/swap/disk/jaringan/suhu/uptime, grafik riwayat (`1h`/`24h`/`7d`), Docker container read-only, alert Telegram keluar, dashboard mobile-first PWA (5 tab navigasi bawah + ikon SVG lokal), badge README — **Selesai**.
- **v0.2**: Kesehatan disk SMART via `host-helper`, status baterai & charger, deteksi shutdown tidak wajar — **Selesai**.
- **v0.3**: Cek kesehatan mount (`MONITORED_MOUNTS`), webhook keluar ke n8n, TOTP 2FA — **Selesai**.

### Sisa Item PRD (Opsional / Lingkungan Target)
- [ ] **Grafik `uPlot` (`app/static/vendor/uplot/`)** *(opsional)*: PRD mencantumkan `uPlot`, sedangkan implementasi saat ini memakai SVG polyline lokal (lebih ringan, 0 dependensi). Putuskan apakah tetap memakai SVG atau menambah aset `uPlot` lokal.
- [ ] **Screenshot Aktual (`docs/screenshots/`)**: Ambil screenshot tampilan mobile & desktop setelah terpasang di server dan simpan di `docs/screenshots/`.

---

## 3. Checklist Final Sebelum & Saat Instalasi di Server Pribadi (Gate A, B, C)

- [ ] **Verifikasi CI di GitHub (`Gate A`)**: Buka Pull Request untuk branch `feat/issue1-mvp-v0.1` ke `main` agar workflow `CI Security & Tests` (`gitleaks`, `ruff`, `bandit`, `pip-audit`, `pytest`) berjalan dan berstatus hijau pada commit terbaru.
- [ ] **Konfigurasi Aman `.env` Saat Instalasi**:
  - Isi `BIND_HOST` dengan IP ZeroTier atau IP LAN statis (**jangan** `0.0.0.0`).
  - Isi `SESSION_SECRET` dengan string acak minimal 32 byte (`openssl rand -hex 32`).
  - Set `SECURE_COOKIES=true` jika menggunakan HTTPS (Caddy), atau `false` jika HTTP internal.
- [ ] **Uji Hardening & Scan Image (`Gate B` di Linux Host)**:
  - Jalankan `docker compose -f deploy/docker-compose.yml up -d --build`.
  - Scan image dengan `trivy image ...`.
  - Uji `GET /api/metrics/current` tanpa login (`401`), `GET /docs` (`404`), dan cek header lewat `curl -I`.
  - Pindai port dari perangkat lain untuk memastikan port tidak terbuka ke `0.0.0.0` / internet publik.
  - Pastikan container berjalan non-root (`docker exec observer id`) dan ukur RAM/CPU idle di server target.
- [ ] **Audit Publik (`Gate C`, jika repo dibuka ke publik)**:
  - Scan seluruh riwayat git dengan `gitleaks` dan uji instalasi dari nol pada mesin bersih mengikuti `README.md`.
