from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from app.collector.battery import collect_battery
from app.collector.disk_health import latest_disk_health
from app.collector.mounts import check_mounts, parse_monitored_mounts
from app.collector.system import collect_disks, collect_system_metrics
from app.config import Settings, get_settings
from app.database import db_session
from app.security.auth import get_current_user

router = APIRouter(prefix="/api", tags=["metrics"])


@router.get("/metrics/current")
def current_metrics(
    _: dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    data = collect_system_metrics()
    data["battery"] = collect_battery(settings.power_supply_dir)
    return data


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
    settings: Settings = Depends(get_settings),
) -> dict[str, list[dict[str, Any]]]:
    return {
        "disks": collect_disks(),
        "smart": latest_disk_health(settings.db_path),
        "mounts": check_mounts(parse_monitored_mounts(settings.monitored_mounts)),
    }
