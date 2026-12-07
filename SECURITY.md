# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability in ObServer, please report it privately to the repository maintainer instead of opening a public issue.

## Security Architecture (v0.1)
- **No default credentials**: Initial admin account is created once via `/api/setup`, which is permanently disabled afterward.
- **Least-privilege Docker**: Container runs as non-root (`observer`, UID `10001`) with `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, and accesses Docker Engine API only through a read-only `docker-socket-proxy`.
- **Network binding**: Intended for ZeroTier/LAN binding (`BIND_HOST`), never exposed to the public internet.
