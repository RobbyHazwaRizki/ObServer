# PRD ObServer

| | |
|---|---|
| **Status** | Draft v0.1 |
| **Tanggal** | 6 Desember 2026 |
| **Jenis** | Product Requirements Document |

---

## 1. Ringkasan

| Item | Isi |
|---|---|
| **Nama** | ObServer |
| **Tujuan** | Monitoring server rumahan dan laptop bekas yang ringan, aman, dan nyaman dibuka dari HP |
| **Target pengguna** | Pemilik homelab atau server pribadi, termasuk pengguna CasaOS |
| **Target awal** | Satu server, satu admin, diakses lewat ZeroTier atau LAN |
| **Tujuan portofolio** | Repo GitHub yang rapi, terdokumentasi, dan menunjukkan praktik keamanan nyata |

### Prioritas produk (berurutan)

1. **Keamanan**
2. Ringan (cocok untuk RAM 4GB)
3. Data akurat dan andal
4. UI jelas dibaca di HP
5. Kelengkapan fitur

> Jika sebuah fitur bentrok dengan keamanan, **fitur yang dikorbankan**, bukan keamanannya.

---

## 2. Gambaran Aplikasi

### Alur pemakaian

1. Pengguna menjalankan `docker compose up -d` di server.
2. Saat pertama dibuka, muncul halaman **setup satu kali** untuk membuat akun admin. Tidak ada password bawaan.
3. Pengguna login dari HP lewat ZeroTier.
4. Halaman **Ringkasan** langsung menjawab pertanyaan: "Server sehat atau tidak?"
5. Jika ada masalah, alert Telegram masuk, lalu pengguna membuka dashboard untuk melihat riwayat penyebabnya.

### Di luar cakupan (sengaja)

- Restart/shutdown lewat HP (ditunda)
- Multi-server
- Multi-user
- Akses dari internet publik

---

## 3. Fitur dan Prioritas

| Fitur | Versi |
|---|---|
| Setup admin pertama, login, logout, sesi aman | v0.1 |
| CPU, RAM, swap, disk, jaringan, suhu, uptime | v0.1 |
| Grafik riwayat (1 jam, 24 jam, 7 hari) | v0.1 |
| Status container Docker (read-only) | v0.1 |
| Alert Telegram (disk, RAM, suhu, container mati) | v0.1 |
| Dashboard mobile-first (PWA) | v0.1 |
| Badge statis di README | v0.1 |
| Kesehatan disk (SMART) | v0.2 |
| Status baterai dan charger | v0.2 |
| Deteksi shutdown tidak wajar | v0.2 |
| Cek mount sehat (misal `/DATA`) | v0.3 |
| Webhook ke n8n | v0.3 |
| TOTP 2FA | v0.3 |
| Restart/shutdown | Ditunda, butuh threat model sendiri |

---

## 4. UI/UX Mobile

### Aturan anti "AI slop"

| Dilarang | Gantinya |
|---|---|
| Emoji sebagai ikon atau hiasan | Ikon SVG dari **Lucide** (lisensi ISC) |
| Gradien ungu atau neon, glassmorphism, blob dekoratif | Warna solid, satu warna aksen |
| Kartu seragam penuh teks generik | Angka besar sebagai fokus, label kecil di bawahnya |
| Teks marketing ("Powerful, seamless...") | Label fungsional ("RAM terpakai") |
| Animasi berlebihan | Transisi singkat, hormati `prefers-reduced-motion` |

### Kebijakan ikon

SVG Lucide diunduh dan **disimpan lokal** di `static/icons/`, tidak dimuat dari CDN. Alasannya lebih aman dan tetap berjalan tanpa internet. Hanya ikon yang benar-benar dibutuhkan yang dipakai.

### Prinsip tampilan

- Mobile-first, lebar acuan 360 px, area sentuh minimal 44 px
- Tema gelap dan terang mengikuti pengaturan sistem
- Font memakai system font stack (tanpa memuat font dari luar)
- Status tidak hanya berupa warna: selalu **warna + ikon + teks** (Normal, Waspada, Kritis)
- Navigasi bawah dengan 5 tab

### Halaman

| Halaman | Isi |
|---|---|
| Ringkasan | Status umum, CPU/RAM/disk/suhu sebagai angka besar dengan sparkline, peringatan aktif |
| Metrik | Grafik riwayat dengan pilihan rentang waktu |
| Penyimpanan | Pemakaian disk, hasil SMART, status mount |
| Container | Daftar container dan statusnya |
| Peristiwa | Riwayat boot, shutdown tidak wajar, alert terkirim |
| Pengaturan | Ambang alert, Telegram, ganti password |

---

## 5. Teknologi

| Lapisan | Pilihan | Alasan |
|---|---|---|
| Bahasa | Python (3.12 atau 3.13 untuk Docker) | Cocok untuk psutil |
| Backend | FastAPI + Uvicorn | Ringan, validasi bawaan |
| Data sistem | psutil | Lintas platform |
| Database | SQLite (mode WAL) | Tanpa server tambahan |
| Password | argon2-cffi (Argon2id) | Standar hashing modern |
| Rate limit | slowapi atau implementasi sendiri | Mencegah brute force |
| HTTP keluar | httpx | Untuk Telegram |
| Status Docker | Docker SDK lewat **socket proxy** | Lihat bagian Keamanan |
| Scheduler | Task async bawaan | Tanpa dependensi berat |
| Frontend | HTML, CSS, JS murni (ES modules) | Tanpa build step, ringan |
| Grafik | uPlot | Jauh lebih kecil dibanding Chart.js |
| 2FA (v0.3) | pyotp | TOTP standar |
| Pembungkus | Docker + Compose | Pasang dengan satu perintah |
| HTTPS (opsional) | Caddy | TLS otomatis |

---

## 6. API

### API eksternal yang dipakai

| API | Untuk | Catatan keamanan |
|---|---|---|
| psutil | Metrik sistem | Lokal |
| Docker Engine API | Status container | Lewat proxy read-only |
| smartctl (output JSON) | Kesehatan disk | Lewat host-helper |
| `/sys/class/power_supply` | Baterai dan charger | Read-only |
| Telegram Bot API | Alert | **Hanya koneksi keluar**, tanpa webhook masuk |

### Endpoint internal

Semua endpoint butuh login kecuali yang ditandai.

| Endpoint | Fungsi |
|---|---|
| `GET /api/health` | Cek hidup. **Publik, hanya mengembalikan `ok`**, tanpa detail |
| `POST /api/setup` | Membuat admin pertama. **Hanya aktif jika belum ada user**, lalu nonaktif permanen |
| `POST /api/auth/login` | Login |
| `POST /api/auth/logout` | Logout |
| `GET /api/metrics/current` | Kondisi terkini |
| `GET /api/metrics/history?range=24h` | Data grafik |
| `GET /api/disks` | Pemakaian disk dan SMART |
| `GET /api/containers` | Status container |
| `GET /api/events` | Riwayat peristiwa |
| `GET /api/settings` | Baca konfigurasi |
| `PUT /api/settings` | Ubah konfigurasi |
| `POST /api/alerts/test` | Kirim alert uji |

Dokumentasi otomatis (`/docs` dan `/openapi.json`) **dimatikan di mode produksi**.

---

## 7. Data dan Retensi

| Tabel | Isi | Retensi |
|---|---|---|
| `metrics` | Data mentah per 10-15 detik | 7 hari |
| `metrics_hourly` | Rata-rata per jam | 90 hari |
| `disk_health` | Hasil SMART | 90 hari |
| `events` | Boot, shutdown, alert | 1 tahun |
| `users`, `sessions` | Akun (hanya hash) dan sesi | Sesuai masa berlaku |
| `audit_log` | Login dan perubahan pengaturan | 1 tahun |

---

## 8. Struktur Folder

```
observer/
├── app/
│   ├── main.py
│   ├── config.py              # baca env, validasi saat start
│   ├── database.py
│   ├── security/
│   │   ├── auth.py            # login, sesi, Argon2id
│   │   ├── ratelimit.py
│   │   ├── headers.py         # CSP dan security headers
│   │   └── csrf.py
│   ├── collector/
│   │   ├── system.py
│   │   ├── battery.py
│   │   ├── docker_stats.py
│   │   ├── disk_health.py     # baca JSON dari host-helper
│   │   └── events.py
│   ├── routers/
│   ├── alerts/
│   │   ├── rules.py
│   │   └── telegram.py
│   └── static/                # semua aset lokal, tanpa CDN
│       ├── index.html
│       ├── css/
│       ├── js/
│       ├── vendor/uplot/
│       ├── icons/             # SVG Lucide terpilih
│       └── manifest.json
├── host-helper/               # skrip kecil di host
│   ├── smart-report.sh
│   ├── boot-report.sh
│   └── observer-helper.timer / .service
├── deploy/
│   ├── docker-compose.yml
│   └── Caddyfile.example
├── docs/
│   ├── PRD.md
│   ├── THREAT-MODEL.md
│   ├── SECURITY-CHECKLIST.md
│   └── screenshots/
├── tests/
│   └── security/              # tes bypass auth, header, rate limit
├── .github/workflows/         # CI: scan keamanan otomatis
├── Dockerfile
├── requirements.txt           # versi dipatok (pinned)
├── .env.example
├── .gitignore
├── SECURITY.md
├── LICENSE
└── README.md
```

---

## 9. Keamanan (Prioritas Nomor 1)

### 9.1 Model ancaman

| Ancaman | Penanggulangan |
|---|---|
| Orang asing mengakses dashboard | Hanya bisa dijangkau lewat ZeroTier/LAN, wajib login |
| Tebak password (brute force) | Rate limit, penguncian bertahap, Argon2id, panjang password minimum |
| Pencurian sesi | Cookie `HttpOnly`, `Secure`, `SameSite=Strict`, masa berlaku pendek |
| Serangan lewat browser (XSS, CSRF) | CSP ketat tanpa inline script, token CSRF, tanpa CDN pihak ketiga |
| Kebocoran rahasia ke GitHub | `.env` di-ignore, scan secret di CI dan riwayat git |
| Kompromi lewat dependensi | Versi dipatok, `pip-audit`, Dependabot, scan image |
| Container dibobol lalu menguasai host | Non-root, filesystem read-only, `cap_drop: ALL`, tanpa akses `docker.sock` langsung |
| Injeksi perintah atau SQL | Tanpa `shell=True`, argumen subprocess tetap, query terparameter, validasi Pydantic |
| Kebocoran informasi | `/docs` mati, error generik ke klien, log tanpa rahasia |

### 9.2 Kontrol utama

| Area | Aturan |
|---|---|
| **Jaringan** | Port di-bind hanya ke IP ZeroTier/LAN, **bukan `0.0.0.0`**. Jangan port-forward ke internet |
| **Autentikasi** | Tanpa password bawaan. Setup pertama memaksa pembuatan akun. Semua endpoint terkunci kecuali `health` |
| **Docker socket** | **Jangan mount `docker.sock` langsung** (setara akses root ke host). Pakai *docker-socket-proxy* yang hanya mengizinkan baca daftar container |
| **Akses disk (SMART)** | Container **tidak** diberi akses perangkat disk. Skrip kecil di host (timer systemd) menjalankan `smartctl` dan menulis JSON, container hanya membaca file itu secara read-only |
| **Container** | `user` non-root, `read_only: true`, `tmpfs` untuk `/tmp`, `cap_drop: [ALL]`, `no-new-privileges`, `mem_limit`, `pids_limit` |
| **Header** | CSP ketat, `X-Content-Type-Options`, `frame-ancestors 'none'`, `Referrer-Policy` |
| **Telegram** | Token di env, hanya satu `chat_id` yang diizinkan, koneksi keluar saja |
| **Log** | Audit login dan perubahan pengaturan; token dan password tidak pernah dicatat |
| **Restart/shutdown** | Tidak ada di v0.x. Jika nanti ditambahkan: wajib 2FA, konfirmasi ganda, dan aturan `sudoers` yang sangat sempit |

### 9.3 Gerbang keamanan (dicek berulang)

| Gerbang | Kapan | Isi |
|---|---|---|
| **Gate A** | Setiap commit (otomatis di CI) | `gitleaks` (secret), `bandit` (analisis kode), `pip-audit` (kerentanan paket), `ruff` (lint) |
| **Gate B** | Setiap rilis (v0.1, v0.2, v0.3) | Scan image dengan `trivy`; coba semua endpoint **tanpa login** (harus 401); uji rate limit dan penguncian; cek header lewat `curl -I`; pindai port dari perangkat lain; pastikan container jalan non-root; periksa `docker history` tidak memuat secret |
| **Gate C** | Sebelum repo dibuat publik | Scan **seluruh riwayat git** untuk secret; tinjau manual semua pemanggilan subprocess dan query; tinjau ulang semua dependensi; instal dari nol mengikuti README di mesin bersih; lengkapi `SECURITY.md` |

> Catatan: tidak ada sistem yang bisa dijamin 100% aman. Karena itu gerbang di atas diulang di setiap rilis, dan kode sebaiknya ditinjau juga oleh orang lain sebelum dipublikasikan.

---

## 10. Target Non-Fungsional

Target awal, harus diukur di ASUS X441B setelah aplikasi jadi.

| Metrik | Target |
|---|---|
| RAM saat idle | Puluhan MB (batas keras lewat `mem_limit`) |
| CPU saat idle | Mendekati 0% |
| Ukuran database | Dibatasi retensi, ada pembersihan otomatis |
| Muat halaman di HP | Cepat, tanpa aset eksternal |

---

## 11. Roadmap

| Versi | Isi | Gerbang |
|---|---|---|
| **v0.1** | Auth, metrik inti, grafik, status Docker, alert Telegram, UI mobile | A + B |
| **v0.2** | SMART, baterai/charger, deteksi shutdown tidak wajar | A + B |
| **v0.3** | Cek mount, webhook n8n, TOTP | A + B |
| **Publik** | Rilis GitHub | A + B + **C** |
| **Nanti** | Restart/shutdown dengan threat model terpisah | Ulang A + B + C |

---

## 12. Risiko

| Risiko | Mitigasi |
|---|---|
| Windows memblokir `.exe` saat development | Selalu pakai `python -m ...` |
| Python 3.14 terlalu baru untuk sebagian paket | Samakan versi di Docker dengan yang teruji, patok versi |
| Server mati mendadak menghentikan collector | Deteksi shutdown tidak wajar dan alert eksternal opsional |
| Host-helper menambah kompleksitas pemasangan | Skrip pemasangan satu perintah dan dokumentasi jelas |
