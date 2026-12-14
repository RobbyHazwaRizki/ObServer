from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_HOURS,
    _hash_token,
    check_rate_limit,
    clear_failed_attempts,
    create_session,
    delete_session,
    get_current_user,
    record_failed_attempt,
    require_csrf,
    verify_password,
)
from app.security.totp import (
    check_totp_attempts,
    clear_totp_failures,
    decrypt_secret,
    record_totp_failure,
    verify_code,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class Verify2FARequest(BaseModel):
    challenge_token: str = Field(min_length=16, max_length=128)
    code: str = Field(min_length=6, max_length=10)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)

    with db_session(settings.db_path) as conn:
        user = conn.execute(
            "SELECT id, username, password_hash, totp_enabled FROM users WHERE username = ?",
            (payload.username,),
        ).fetchone()

        if not user or not verify_password(payload.password, user["password_hash"]):
            record_failed_attempt(client_ip)
            conn.execute(
                "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
                (user["id"] if user else None, "login_failed", client_ip),
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        if user["totp_enabled"]:
            raw_challenge = secrets.token_urlsafe(32)
            challenge_hash = _hash_token(raw_challenge, settings.session_secret)
            expires_at = (
                datetime.now(timezone.utc) + timedelta(minutes=5)
            ).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "INSERT INTO pending_2fa (user_id, token_hash, expires_at) VALUES (?, ?, ?)",
                (user["id"], challenge_hash, expires_at),
            )
            return {"status": "2fa_required", "challenge_token": raw_challenge}

        clear_failed_attempts(client_ip)
        raw_token, csrf_token = create_session(conn, user["id"], settings.session_secret)
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["id"], "login_success", client_ip),
        )

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return {"status": "ok", "csrf_token": csrf_token}


@router.post("/verify-2fa")
def verify_2fa(
    payload: Verify2FARequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    check_totp_attempts(client_ip)
    challenge_hash = _hash_token(payload.challenge_token, settings.session_secret)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with db_session(settings.db_path) as conn:
        pending = conn.execute(
            """
            SELECT p.id, p.user_id, p.expires_at, u.totp_secret_enc
            FROM pending_2fa p
            JOIN users u ON u.id = p.user_id
            WHERE p.token_hash = ? AND u.totp_enabled = 1
            """,
            (challenge_hash,),
        ).fetchone()

        if not pending or pending["expires_at"] <= now_str or not pending["totp_secret_enc"]:
            if pending:
                conn.execute("DELETE FROM pending_2fa WHERE id = ?", (pending["id"],))
            record_totp_failure(client_ip)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired 2FA challenge",
            )

        secret = decrypt_secret(
            pending["totp_secret_enc"],
            f"totp:secret:{pending['user_id']}",
            settings.session_secret,
        )
        if not verify_code(secret, payload.code):
            record_totp_failure(client_ip)
            conn.execute(
                "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
                (pending["user_id"], "2fa_failed", client_ip),
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid 2FA code",
            )

        conn.execute("DELETE FROM pending_2fa WHERE id = ?", (pending["id"],))
        clear_totp_failures(client_ip)
        clear_failed_attempts(client_ip)
        raw_token, csrf_token = create_session(conn, pending["user_id"], settings.session_secret)
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (pending["user_id"], "login_2fa_success", client_ip),
        )

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookies,
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return {"status": "ok", "csrf_token": csrf_token}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token:
        with db_session(settings.db_path) as conn:
            delete_session(conn, raw_token, settings.session_secret)
            client_ip = request.client.host if request.client else None
            conn.execute(
                "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
                (user["user_id"], "logout", client_ip),
            )

    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "ok"}


@router.get("/csrf")
def get_csrf_token(
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    return {"csrf_token": user["csrf_token"]}
