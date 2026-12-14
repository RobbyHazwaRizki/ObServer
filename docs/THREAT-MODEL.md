# Threat Model ObServer

## Aset yang Dilindungi
1. Kredensial admin (password hash Argon2id, secret TOTP terenkripsi, token sesi).
2. Akses ke host server (Docker daemon, filesystem host, perangkat disk).
3. Token integrasi keluar (`TELEGRAM_BOT_TOKEN`, `webhook_url` n8n).

## Ancaman & Mitigasi
| Ancaman | Mitigasi |
|---|---|
| Akses tidak sah ke dashboard | Bind port hanya ke IP ZeroTier/LAN (`BIND_HOST`), wajib login untuk seluruh `/api/*` kecuali `/api/health` & `/api/setup` (satu kali). |
| Brute force login / 2FA | Rate-limit & lockout bertahap pada `/api/auth/login` dan `/api/auth/verify-2fa`, Argon2id, panjang password minimal 12 karakter. |
| Pembajakan sesi / XSS / CSRF | Cookie `HttpOnly`, `SameSite=Strict`, `Secure` (HTTPS), CSP ketat tanpa inline script, token `X-CSRF-Token`, sanitasi DOM. |
| Container escape / eskalasi hak akses | Non-root user (`observer` UID `10001`), `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, tanpa mount `docker.sock` langsung (via `docker-socket-proxy` read-only), tanpa akses raw disk (via `host-helper` read-only JSON). |
| Kebocoran rahasia | `.env` di-ignore, `/docs` & `/openapi.json` nonaktif di mode `production`, token tidak pernah dicatat ke log atau response API. |
