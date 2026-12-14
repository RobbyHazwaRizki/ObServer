from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator

from app.alerts.rules import get_alert_thresholds
from app.alerts.webhook import validate_webhook_url
from app.config import Settings, get_settings
from app.database import db_session, get_setting
from app.security.auth import (
    SESSION_COOKIE_NAME,
    _hash_token,
    get_current_user,
    hash_password,
    require_csrf,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["settings"])


class SettingsUpdate(BaseModel):
    ram_threshold: float = Field(ge=10.0, le=100.0)
    disk_threshold: float = Field(ge=10.0, le=100.0)
    temp_threshold: float = Field(ge=30.0, le=120.0)
    battery_threshold: float = Field(default=20.0, ge=1.0, le=100.0)
    alert_cooldown_seconds: float = Field(ge=60.0, le=86400.0)
    webhook_url: str | None = Field(default=None, max_length=2048)
    webhook_enabled: bool = False

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return ""
        return validate_webhook_url(value)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


@router.get("/events")
def list_events(
    limit: int = Query(default=50, ge=1, le=200),
    _: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, list[dict[str, Any]]]:
    with db_session(settings.db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, event_type, message, created_at
            FROM events
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return {"events": [dict(row) for row in rows]}


@router.get("/settings")
def read_settings(
    _: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    thresholds = get_alert_thresholds(settings.db_path)
    webhook_url = get_setting(settings.db_path, "webhook_url")
    webhook_enabled = get_setting(settings.db_path, "webhook_enabled", "false") == "true"
    return {
        **thresholds,
        "telegram_configured": bool(
            settings.telegram_bot_token and settings.telegram_chat_id
        ),
        "webhook_configured": bool(webhook_url and webhook_enabled),
        "webhook_enabled": webhook_enabled,
    }


@router.put("/settings")
def update_settings(
    payload: SettingsUpdate,
    request: Request,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if "webhook_url" in updates and updates["webhook_url"] is None:
        updates["webhook_url"] = ""
    public_updates = {key: value for key, value in updates.items() if key != "webhook_url"}
    with db_session(settings.db_path) as conn:
        for key, value in updates.items():
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = datetime('now')
                """,
                (key, str(value).lower() if isinstance(value, bool) else str(value)),
            )
        client_ip = request.client.host if request.client else None
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["user_id"], "update_settings", client_ip),
        )
    return {"status": "ok", **public_updates}


@router.post("/settings/password")
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    user: dict[str, Any] = Depends(require_csrf),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    with db_session(settings.db_path) as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (user["user_id"],),
        ).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Current password is incorrect",
            )
        new_hash = hash_password(payload.new_password)
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (new_hash, user["user_id"]),
        )
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)
        if raw_token:
            current_hash = _hash_token(raw_token, settings.session_secret)
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user["user_id"], current_hash),
            )
        else:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["user_id"],))
        client_ip = request.client.host if request.client else None
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (user["user_id"], "change_password", client_ip),
        )
    return {"status": "ok", "message": "Password updated"}
