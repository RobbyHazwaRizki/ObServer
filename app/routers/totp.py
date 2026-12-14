from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import get_current_user, require_csrf, verify_password
from app.security.totp import (
    check_totp_attempts,
    decrypt_secret,
    generate_secret,
    provisioning_uri,
    record_totp_failure,
    encrypt_secret,
    verify_code,
)

router = APIRouter(prefix="/api/2fa", tags=["2fa"])


class CurrentPasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)


class ConfirmTotpRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


def _get_user(conn, user_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT id, username, totp_secret_enc, totp_pending_enc, totp_enabled "
        "FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def _check_current_password(
    conn,
    user_id: int,
    password: str,
) -> None:
    row = conn.execute(
        "SELECT password_hash FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect",
        )


@router.get("/status")
def get_2fa_status(
    user: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    with db_session(settings.db_path) as conn:
        row = conn.execute(
            "SELECT totp_enabled FROM users WHERE id = ?", (user["user_id"],)
        ).fetchone()
    return {"enabled": bool(row and row["totp_enabled"])}


@router.post("/enable")
def enable(
    payload: CurrentPasswordRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    with db_session(settings.db_path) as conn:
        current = _get_user(conn, user["user_id"])
        if not current:
            raise HTTPException(status_code=404, detail="User not found")
        if current["totp_enabled"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="2FA is already enabled",
            )
        _check_current_password(conn, user["user_id"], payload.current_password)

        secret = generate_secret()
        conn.execute(
            """
            UPDATE users
            SET totp_pending_enc = ?, totp_enabled = 0
            WHERE id = ?
            """,
            (
                encrypt_secret(
                    secret,
                    f"totp:pending:{user['user_id']}",
                    settings.session_secret,
                ),
                user["user_id"],
            ),
        )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["user_id"], "totp_enable_pending", request.client.host if request.client else None),
        )

    return {
        "secret": secret,
        "provisioning_uri": provisioning_uri(secret, current["username"]),
        "message": "Scan the QR/secret in your authenticator app, then confirm with the 6-digit code.",
    }


@router.post("/confirm")
def confirm(
    payload: ConfirmTotpRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    check_totp_attempts(user["user_id"])
    with db_session(settings.db_path) as conn:
        current = _get_user(conn, user["user_id"])
        if not current:
            raise HTTPException(status_code=404, detail="User not found")
        if current["totp_enabled"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="2FA is already enabled",
            )
        _check_current_password(conn, user["user_id"], payload.current_password)
        if not current["totp_pending_enc"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="TOTP activation was not started",
            )

        try:
            secret = decrypt_secret(
                current["totp_pending_enc"],
                f"totp:pending:{user['user_id']}",
                settings.session_secret,
            )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid TOTP activation state",
            )

        if not verify_code(secret, payload.code):
            record_totp_failure(user["user_id"])
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid 2FA code",
            )

        conn.execute(
            """
            UPDATE users
            SET totp_secret_enc = ?, totp_pending_enc = NULL, totp_enabled = 1
            WHERE id = ?
            """,
            (
                encrypt_secret(
                    secret,
                    f"totp:secret:{user['user_id']}",
                    settings.session_secret,
                ),
                user["user_id"],
            ),
        )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["user_id"], "totp_enabled", request.client.host if request.client else None),
        )

    return {"enabled": True}


@router.post("/disable")
def disable(
    payload: CurrentPasswordRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    with db_session(settings.db_path) as conn:
        current = _get_user(conn, user["user_id"])
        if not current:
            raise HTTPException(status_code=404, detail="User not found")
        if not current["totp_enabled"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="2FA is not enabled",
            )
        _check_current_password(conn, user["user_id"], payload.current_password)

        conn.execute(
            """
            UPDATE users
            SET totp_secret_enc = NULL, totp_pending_enc = NULL, totp_enabled = 0
            WHERE id = ?
            """,
            (user["user_id"],),
        )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["user_id"], "totp_disabled", request.client.host if request.client else None),
        )

    return {"enabled": False}