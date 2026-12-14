from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import check_rate_limit, hash_password, record_failed_attempt

router = APIRouter(prefix="/api/setup", tags=["setup"])


class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)


@router.get("/status")
def setup_status(settings: Settings = Depends(get_settings)) -> dict[str, bool]:
    with db_session(settings.db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        needs_setup = (row["cnt"] == 0) if row else True
    return {"needs_setup": needs_setup}


@router.post("", status_code=status.HTTP_201_CREATED)
def initial_setup(
    payload: SetupRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)

    with db_session(settings.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if row and row["cnt"] > 0:
            record_failed_attempt(client_ip)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Setup is already completed",
            )

        password_hash = hash_password(payload.password)
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (payload.username, password_hash),
        )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, ip_address) VALUES (?, ?, ?)",
            (cursor.lastrowid, "initial_setup", client_ip),
        )

    return {"status": "ok", "message": "Admin account created"}
