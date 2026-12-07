# ObServer

![Version](https://img.shields.io/badge/version-v0.1-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Lightweight, security-first homelab server monitoring dashboard (FastAPI + SQLite WAL + Mobile-First PWA).

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and fill in `BIND_HOST` (ZeroTier/LAN IP) and `SESSION_SECRET` (min 32 bytes):
   ```bash
   cp .env.example .env
   ```
2. Start the stack:
   ```bash
   docker compose -f deploy/docker-compose.yml up -d --build
   ```
3. Open `http://<BIND_HOST>:<BIND_PORT>/` to complete the one-time admin setup.

## Features (v0.1)
- Argon2id authentication, `HttpOnly` + `SameSite=Strict` session cookies, CSRF protection, and progressive login rate-limiting.
- System metrics (`CPU`, `RAM`, `Swap`, `Disk`, `Temperature`, `Uptime`) with SQLite WAL retention (`7d` raw, `90d` hourly).
- Read-only Docker container monitoring via `docker-socket-proxy`.
- Outbound-only Telegram threshold alerts.
- Mobile-first PWA with zero external CDN dependencies.
