# [Review] Gap Analysis & Hal yang Belum Selesai (v0.1, v0.2, v0.3)

> Dokumen acuan: [PRD observer.md](./PRD%20observer.md), [issueapi.md](./issueapi.md), [issue1.md](./issue1.md), [issue2.md](./issue2.md)  
> Hasil pengecekan saat ini: `pytest -v` (**9 passed**) dan `ruff check app tests` (**All checks passed**).

---

## 1. Frontend & UI Mobile (`app/static/`)

- [ ] **Lengkapi halaman Pengaturan (`app/static/js/app.js`)**:
  - Tambahkan form **ganti password admin** (`POST /api/settings/password`).
  - Tambahkan form **konfigurasi & uji webhook n8n** (`webhook_url`, `webhook_enabled`, tombol `POST /api/alerts/webhook/test`).
  - Tambahkan kontrol **manajemen TOTP 2FA** (`GET /api/2fa/status`, `POST /api/2fa/enable`, `POST /api/2fa/confirm`, `POST /api/2fa/disable`).
  - Tampilkan pesan umpan balik (berhasil/gagal) saat menyimpan pengaturan atau mengirim uji Telegram/webhook.
- [ ] **Aset Lokal sesuai PRD (`app/static/`)**:
  - Tambahkan `app/static/vendor/uplot/` untuk grafik riwayat menggunakan `uPlot` (saat ini masih memakai polyline SVG sederhana).
  - Tambahkan ikon SVG **Lucide** lokal di `app/static/icons/` dan pasangkan pada indikator status (`Normal`, `Waspada`, `Kritis`) serta tab navigasi (saat ini baru ada `icon.svg`).
- [ ] **Halaman Ringkasan & Navigasi**:
  - Tambahkan daftar **peringatan aktif** dan **sparkline** di halaman Ringkasan (`app/static/js/app.js`).
  - Sesuaikan jumlah tab navigasi bawah (`app/static/index.html`) agar sesuai target PRD (5 tab utama) atau rapikan pengelompokan tab.
- [ ] **Sanitasi DOM / Anti-XSS (`app/static/js/app.js`)**:
  - Hindari menyisipkan data dinamis (`ev.message`, `c.name`, `s.device`, `mt.path`, dll.) langsung ke `innerHTML`; gunakan `textContent` atau helper `escapeHtml`.

---

## 2. Konsistensi Backend & Host Helper

- [ ] **Samakan nama file boot report (`host-helper/boot-report.sh` vs `app/config.py`)**:
  - `host-helper/boot-report.sh` menulis ke `boot-state.json`, sedangkan default `BOOT_REPORT_PATH` di `app/config.py` dan `.env.example` adalah `/host-helper/boot.json`. Samakan keduanya agar deteksi shutdown tidak wajar dari host-helper langsung terbaca.
- [ ] **Teruskan `settings.power_supply_dir` ke `collect_battery()`**:
  - Di `app/routers/metrics.py` dan `app/main.py`, pemanggilan `collect_battery()` belum meneruskan `settings.power_supply_dir` / `cfg.power_supply_dir`.
- [ ] **Rapikan field konfigurasi di `app/config.py`**:
  - Hapus atau gunakan field `host_helper_dir` agar tidak duplikat dengan `smart_report_path` & `boot_report_path`.

---

## 3. Dokumentasi, Keamanan & Verifikasi Rilis

- [ ] **Lengkapi folder `docs/` sesuai PRD**:
  - Buat `docs/THREAT-MODEL.md`, `docs/SECURITY-CHECKLIST.md`, dan `docs/screenshots/`.
- [ ] **Jalankan seluruh tool Gate A secara lokal / CI**:
  - `ruff` dan `pytest` sudah lulus, namun `bandit` dan `pip-audit` belum terpasang di `.venv` lokal (baru didefinisikan di `requirements-dev.txt` dan `.github/workflows/ci.yml`).
- [ ] **Verifikasi Gate B & Uji Target (Linux / ASUS X441B)**:
  - Build & jalankan `docker compose -f deploy/docker-compose.yml up -d --build`.
  - Scan container image dengan `trivy`.
  - Verifikasi `curl -I` untuk security headers, uji port binding hanya ke `BIND_HOST` (bukan `0.0.0.0`), cek container non-root & `docker history` bebas secret.
  - Ukur konsumsi RAM & CPU saat idle di perangkat target (4GB RAM).
- [ ] **Git Commit, Push & Pull Request**:
  - Commit dan push perubahan v0.2 & v0.3 yang saat ini masih berada di working tree.
  - Buat Pull Request di GitHub (serta GitHub Issue jika menggunakan `gh` CLI setelah `gh` terpasang & terautentikasi).
