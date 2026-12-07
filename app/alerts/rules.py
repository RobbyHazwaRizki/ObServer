from __future__ import annotations

import time
from typing import Any

from app.alerts.telegram import TelegramAlertError, send_telegram_message
from app.config import Settings
from app.database import db_session

DEFAULT_THRESHOLDS = {
    "ram_threshold": 85.0,
    "disk_threshold": 85.0,
    "temp_threshold": 80.0,
    "alert_cooldown_seconds": 900.0,
}

_last_alert_sent: dict[str, float] = {}


def get_alert_thresholds(db_path: str) -> dict[str, float]:
    thresholds = dict(DEFAULT_THRESHOLDS)
    with db_session(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        for row in rows:
            if row["key"] in thresholds:
                try:
                    thresholds[row["key"]] = float(row["value"])
                except ValueError:
                    pass
    return thresholds


def _can_send(alert_key: str, cooldown: float) -> bool:
    now = time.monotonic()
    last = _last_alert_sent.get(alert_key, 0.0)
    if now - last >= cooldown:
        _last_alert_sent[alert_key] = now
        return True
    return False


async def evaluate_alerts(
    settings: Settings,
    metrics: dict[str, Any],
    containers: list[dict[str, Any]] | None = None,
) -> list[str]:
    thresholds = get_alert_thresholds(settings.db_path)
    cooldown = thresholds["alert_cooldown_seconds"]
    triggered: list[tuple[str, str]] = []

    if metrics["ram_percent"] >= thresholds["ram_threshold"]:
        triggered.append(
            ("ram_high", f"RAM usage high: {metrics['ram_percent']}%")
        )
    if metrics["disk_percent"] >= thresholds["disk_threshold"]:
        triggered.append(
            ("disk_high", f"Disk usage high: {metrics['disk_percent']}%")
        )
    if (
        metrics.get("temp_celsius") is not None
        and metrics["temp_celsius"] >= thresholds["temp_threshold"]
    ):
        triggered.append(
            ("temp_high", f"Temperature high: {metrics['temp_celsius']}°C")
        )

    if containers:
        for c in containers:
            if c.get("state") in {"exited", "dead"}:
                name = c.get("name") or c.get("id")
                triggered.append(
                    (f"container_down:{name}", f"Container stopped: {name} ({c.get('state')})")
                )

    sent_messages: list[str] = []
    for key, msg in triggered:
        if not _can_send(key, cooldown):
            continue
        with db_session(settings.db_path) as conn:
            conn.execute(
                "INSERT INTO events (event_type, message) VALUES (?, ?)",
                ("alert", msg),
            )
        if settings.telegram_bot_token and settings.telegram_chat_id:
            try:
                await send_telegram_message(
                    bot_token=settings.telegram_bot_token,
                    chat_id=settings.telegram_chat_id,
                    text=f"ObServer Alert: {msg}",
                )
            except TelegramAlertError:
                pass
        sent_messages.append(msg)

    return sent_messages
