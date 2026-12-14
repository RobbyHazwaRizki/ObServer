from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.database import db_session


def read_smart_report(smart_report_path: str) -> list[dict[str, Any]]:
    path = Path(smart_report_path)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

    raw_devices = payload.get("devices")
    if not isinstance(raw_devices, list):
        return []

    results: list[dict[str, Any]] = []
    for entry in raw_devices:
        if not isinstance(entry, dict):
            continue
        dev = str(entry.get("device") or "")
        data = entry.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        smart_status = data.get("smart_status") or {}
        passed = smart_status.get("passed")
        temp_info = data.get("temperature") or {}
        temp_c = temp_info.get("current")
        power_on = (data.get("power_on_time") or {}).get("hours")

        health_status = "healthy" if passed is not False else "failing"
        results.append(
            {
                "device": dev,
                "mountpoint": entry.get("mountpoint"),
                "health_status": health_status,
                "smart_status": "PASSED" if passed is not False else "FAILED",
                "temperature_celsius": float(temp_c) if isinstance(temp_c, (int, float)) else None,
                "power_on_hours": int(power_on) if isinstance(power_on, int) else None,
                "reallocated_sectors": None,
                "pending_sectors": None,
            }
        )
    return results


def collect_disk_health(db_path: str, smart_report_path: str) -> list[dict[str, Any]]:
    devices = read_smart_report(smart_report_path)
    if not devices:
        return []
    with db_session(db_path) as conn:
        for item in devices:
            conn.execute(
                """
                INSERT INTO disk_health (
                    device, mountpoint, health_status, smart_status,
                    temperature_celsius, power_on_hours,
                    reallocated_sectors, pending_sectors
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["device"],
                    item["mountpoint"],
                    item["health_status"],
                    item["smart_status"],
                    item["temperature_celsius"],
                    item["power_on_hours"],
                    item["reallocated_sectors"],
                    item["pending_sectors"],
                ),
            )
    return devices


def latest_disk_health(db_path: str) -> list[dict[str, Any]]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            """
            SELECT d.device, d.mountpoint, d.health_status, d.smart_status,
                   d.temperature_celsius, d.power_on_hours, d.checked_at
            FROM disk_health d
            INNER JOIN (
                SELECT device, MAX(id) AS max_id
                FROM disk_health
                GROUP BY device
            ) latest ON d.id = latest.max_id
            ORDER BY d.device ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]
