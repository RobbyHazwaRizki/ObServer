# Security Checklist (Gate A, B, C)

## Gate A — CI Otomatis (`.github/workflows/ci.yml`)
- [ ] `gitleaks` — tidak ada secret di commit maupun riwayat git.
- [ ] `ruff check app tests` — tidak ada pelanggaran lint.
- [ ] `bandit -r app` — tidak ada temuan keamanan statis.
- [ ] `pip-audit -r requirements.txt` — tidak ada kerentanan dependensi yang diketahui.
- [ ] `pytest -v` — seluruh tes unit & keamanan lulus.

## Gate B — Rilis (v0.1, v0.2, v0.3)
- [ ] Scan container image menggunakan `trivy`.
- [ ] Verifikasi seluruh endpoint terproteksi mengembalikan `401` tanpa login dan `403` tanpa CSRF.
- [ ] Verifikasi `curl -I` mengembalikan header keamanan (`CSP`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`).
- [ ] Pindai port dari perangkat lain untuk memastikan service tidak ter-bind ke `0.0.0.0`.
- [ ] Pastikan container berjalan sebagai non-root dan `docker history` bebas dari secret.

## Gate C — Sebelum Repo Publik
- [ ] Scan seluruh riwayat git dengan `gitleaks`.
- [ ] Tinjau manual seluruh pemanggilan subprocess, query SQL, dan validasi path/URL.
- [ ] Uji instalasi dari nol mengikuti `README.md` di mesin bersih.
