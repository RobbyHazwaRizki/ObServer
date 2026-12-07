from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.database import db_session

SESSION_COOKIE_NAME = "observer_session"
SESSION_TTL_HOURS = 24

_ph = PasswordHasher()

# In-memory login rate limiter / progressive lockout per client IP
_failed_attempts: dict[str, tuple[int, float]] = {}
MAX_FREE_ATTEMPTS = 5
BASE_LOCKOUT_SECONDS = 30
MAX_LOCKOUT_SECONDS = 900


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def _hash_token(raw_token: str, secret: str) -> str:
    key = secret.encode("utf-8") if secret else b"dev-fallback-key"
    return hmac.new(key, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: int, secret: str) -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token, secret)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    conn.execute(
        """
        INSERT INTO sessions (user_id, token_hash, csrf_token, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, token_hash, csrf_token, expires_at),
    )
    return raw_token, csrf_token


def delete_session(conn: sqlite3.Connection, raw_token: str, secret: str) -> None:
    token_hash = _hash_token(raw_token, secret)
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def check_rate_limit(client_ip: str) -> None:
    entry = _failed_attempts.get(client_ip)
    if not entry:
        return
    attempts, locked_until = entry
    now = time.monotonic()
    if now < locked_until:
        retry_after = int(locked_until - now) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


def record_failed_attempt(client_ip: str) -> None:
    attempts, _ = _failed_attempts.get(client_ip, (0, 0.0))
    attempts += 1
    locked_until = 0.0
    if attempts >= MAX_FREE_ATTEMPTS:
        exponent = attempts - MAX_FREE_ATTEMPTS
        lockout = min(BASE_LOCKOUT_SECONDS * (2**exponent), MAX_LOCKOUT_SECONDS)
        locked_until = time.monotonic() + lockout
    _failed_attempts[client_ip] = (attempts, locked_until)


def clear_failed_attempts(client_ip: str) -> None:
    _failed_attempts.pop(client_ip, None)


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    token_hash = _hash_token(raw_token, settings.session_secret)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with db_session(settings.db_path) as conn:
        row = conn.execute(
            """
            SELECT s.id AS session_id, s.csrf_token, s.expires_at, u.id AS user_id, u.username
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()

        if not row or row["expires_at"] <= now_str:
            if row:
                conn.execute("DELETE FROM sessions WHERE id = ?", (row["session_id"],))
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session",
            )

        return {
            "user_id": row["user_id"],
            "username": row["username"],
            "csrf_token": row["csrf_token"],
        }


def require_csrf(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    header_token = request.headers.get("X-CSRF-Token", "")
    if not header_token or not hmac.compare_digest(header_token, user["csrf_token"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )
    return user
