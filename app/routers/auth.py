from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_HOURS,
    check_rate_limit,
    clear_failed_attempts,
    create_session,
    delete_session,
    record_failed_attempt,
    require_csrf,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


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
            "SELECT id, username, password_hash FROM users WHERE username = ?",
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
