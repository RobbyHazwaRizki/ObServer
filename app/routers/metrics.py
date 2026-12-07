from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from app.collector.system import collect_disks, collect_system_metrics
from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import get_current_user

router = APIRouter(prefix="/api", tags=["metrics"])


@router.get("/metrics/current")
def current_metrics(
    _: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return collect_system_metrics()


@router.get("/metrics/history")
def metrics_history(
    range: Literal["1h", "24h", "7d"] = Query(default="1h"),
    _: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    with db_session(settings.db_path) as conn:
        if range == "1h":
            rows = conn.execute(
                """
                SELECT timestamp AS ts, cpu_percent AS cpu, ram_percent AS ram, disk_percent AS disk
                FROM metrics
                WHERE timestamp >= datetime('now', '-1 hour')
                ORDER BY timestamp ASC
                """
            ).fetchall()
        elif range == "24h":
            rows = conn.execute(
                """
                SELECT timestamp AS ts, cpu_percent AS cpu, ram_percent AS ram, disk_percent AS disk
                FROM metrics
                WHERE timestamp >= datetime('now', '-24 hours')
                ORDER BY timestamp ASC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT hour_timestamp AS ts, cpu_avg AS cpu, ram_avg AS ram, disk_avg AS disk
                FROM metrics_hourly
                WHERE hour_timestamp >= datetime('now', '-7 days')
                ORDER BY hour_timestamp ASC
                """
            ).fetchall()

    points = [dict(row) for row in rows]
    return {"range": range, "points": points}


@router.get("/disks")
def list_disks(
    _: dict[str, Any] = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    return {"disks": collect_disks()}
