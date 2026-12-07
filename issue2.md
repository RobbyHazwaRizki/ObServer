# [Roadmap v0.2 & v0.3] ObServer — SMART Disk, Baterai, Deteksi Shutdown Tidak Wajar, Cek Mount, Webhook n8n & TOTP 2FA

> Dokumen acuan: [PRD observer.md](./PRD%20observer.md) & [issue1.md](./issue1.md)  
> Target rilis: **v0.2** & **v0.3** (digabung)  
> Prinsip utama: **Keamanan > Ringan (RAM 4GB) > Data Akurat & Andal > UI Jelas di HP > Kelengkapan Fitur**

---

## Ringkasan Tujuan

Melanjutkan fondasi **v0.1** agar **ObServer** memiliki pemantauan perangkat keras laptop/homelab yang lebih lengkap (**v0.2**) serta integrasi otomasi & lapisan autentikasi tambahan (**v0.3**), tetap dengan prinsip least-privilege tanpa memberikan akses perangkat mentah (`raw disk`) atau `docker.sock` langsung ke dalam container.

### Di Luar Cakupan
- Restart/shutdown server dari dashboard (ditunda, memerlukan threat model terpisah, 2FA wajib, konfirmasi ganda, dan aturan `sudoers` sempit).
- Multi-server, multi-user, dan akses internet publik langsung.

---

## Bagian A — Fitur v0.2 (Hardware & Reliabilitas)

### 1. Host Helper (`host-helper/`)
Container **dilarang** diberi akses langsung ke device disk (`/dev/sd*`, `/dev/nvme*`). Sebagai gantinya, skrip di host berjalan via `systemd` timer:
- [ ] Buat `host-helper/smart-report.sh`: menjalankan `smartctl --json` dengan argumen tetap (tanpa `shell=True`/input dinamis) dan menulis output JSON ke direktori read-only yang di-mount ke container.
- [ ] Buat `host-helper/boot-report.sh`: mencatat status boot dan menandai shutdown bersih vs tidak wajar.
- [ ] Buat `host-helper/observer-helper.service` & `host-helper/observer-helper.timer` serta dokumentasi instalasi singkat.

### 2. Kesehatan Disk / SMART (`app/collector/disk_health.py`)
- [ ] Tambahkan tabel `disk_health` pada [app/database.py](./app/database.py) dengan kebijakan retensi **90 hari** dan pembersihan otomatis di `cleanup_retention()`.
- [ ] Implementasikan `app/collector/disk_health.py` untuk membaca & memvalidasi file JSON hasil `smartctl` dari host-helper secara read-only.
- [ ] Perbarui `GET /api/disks` agar mengembalikan pemakaian disk sekaligus status kesehatan SMART.
- [ ] Tambahkan rule alert di [app/alerts/rules.py](./app/alerts/rules.py) jika status SMART menurun/gagal.

### 3. Status Baterai & Charger (`app/collector/battery.py`)
- [ ] Implementasikan `app/collector/battery.py` untuk membaca `/sys/class/power_supply` secara read-only (persentase baterai, status charger/AC `charging`/`discharging`/`full`).
- [ ] Sertakan data baterai & status AC di `GET /api/metrics/current` (opsional `null` jika berjalan di mesin tanpa baterai).
- [ ] Tambahkan rule alert saat charger terputus (listrik mati) atau baterai di bawah ambang kritis.

### 4. Deteksi Shutdown Tidak Wajar (`app/collector/events.py`)
- [ ] Implementasikan `app/collector/events.py` untuk mendeteksi shutdown tidak wajar (misal heartbeat terakhir terputus tanpa event shutdown bersih saat boot berikutnya).
- [ ] Catat peristiwa `unclean_shutdown` ke tabel `events` (retensi **1 tahun**) dan kirim alert Telegram saat server kembali menyala.

---

## Bagian B — Fitur v0.3 (Integrasi & Keamanan Lanjut)

### 5. Cek Kesehatan Mount (`app/collector/system.py` / `mounts`)
- [ ] Tambahkan konfigurasi daftar mount point yang dipantau (misal `/DATA`) melalui environment/settings dengan validasi path ketat.
- [ ] Periksa keberadaan, status mount, dan keterbacaan path secara berkala; kirim alert jika mount hilang/terputus.
- [ ] Perbarui `GET /api/disks` (atau tambahkan field `mounts`) dan tampilkan status mount di halaman **Penyimpanan**.

### 6. Webhook ke n8n (`app/alerts/webhook.py`)
- [ ] Implementasikan pengirim webhook keluar di `app/alerts/webhook.py` menggunakan `httpx.AsyncClient` untuk meneruskan event/alert ke n8n.
- [ ] Validasi URL webhook di `app/config.py` / `app/routers/settings.py`, gunakan timeout singkat, dan jangan pernah mencatat token/header rahasia atau URL rahasia ke log/error API.
- [ ] Tambahkan konfigurasi & tombol uji webhook di halaman **Pengaturan** (`POST /api/alerts/test` atau endpoint test khusus webhook dengan proteksi CSRF).

### 7. Autentikasi Dua Faktor — TOTP 2FA (`app/security/` & `app/routers/auth.py`)
- [ ] Tambahkan dependensi `pyotp` (versi dipatok di `requirements.txt`).
- [ ] Tambahkan kolom/tabel penyimpanan secret TOTP terenkripsi atau terikat session/user di SQLite.
- [ ] Sediakan endpoint aktivasi, verifikasi, dan penonaktifan TOTP 2FA (wajib login + CSRF + verifikasi password saat ini).
- [ ] Perbarui alur `POST /api/auth/login` (atau tambahkan `POST /api/auth/verify-2fa`) agar mewajibkan kode TOTP saat 2FA aktif, tetap dengan rate-limit dan lockout bertahap.

---

## Bagian C — Pembaruan UI Mobile & Deployment

- [ ] **UI Ringkasan**: tampilkan status baterai/charger (jika ada) dan ringkasan peringatan SMART/mount/2FA.
- [ ] **UI Penyimpanan**: tampilkan hasil kesehatan SMART dan status mount sehat (dengan indikator warna + ikon + teks: `Normal`, `Waspada`, `Kritis`).
- [ ] **UI Peristiwa**: tampilkan riwayat `unclean_shutdown` dan event alert webhook.
- [ ] **UI Pengaturan**: tambahkan pengaturan webhook n8n dan manajemen TOTP 2FA.
- [ ] Perbarui `deploy/docker-compose.yml` untuk mount read-only direktori output `host-helper` dan `/sys/class/power_supply:ro` (opsional/aman).

---

## Kriteria Selesai (Definition of Done)

- [ ] **Gerbang Keamanan A (CI)**: `gitleaks`, `bandit`, `pip-audit`, `ruff`, dan `pytest` (termasuk tes keamanan 2FA, validasi input/path mount, dan SSRF/error handling webhook) seluruhnya lulus.
- [ ] **Gerbang Keamanan B (Rilis)**: scan container dengan `trivy`, seluruh endpoint baru mengembalikan `401` tanpa login dan `403` tanpa CSRF, container tetap berjalan non-root (`read_only: true`, `cap_drop: [ALL]`), serta penggunaan RAM & CPU saat idle tetap sesuai target perangkat 4GB RAM.
