from __future__ import annotations

import logging
import time
from typing import Any

from app.alerts.telegram import TelegramAlertError, send_telegram_message
from app.alerts.webhook import WebhookError, send_webhook
from app.config import Settings
from app.database import db_session, get_setting

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLDS = {
    "ram_threshold": 85.0,
    "disk_threshold": 85.0,
    "temp_threshold": 80.0,
    "battery_threshold": 20.0,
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
                    logger.warning("Invalid threshold value for key %s", row["key"])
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
    disk_health: list[dict[str, Any]] | None = None,
    mounts: list[dict[str, Any]] | None = None,
    battery: dict[str, Any] | None = None,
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

    if disk_health:
        for d in disk_health:
            if d.get("health_status") == "failing" or d.get("smart_status") == "FAILED":
                dev = d.get("device") or "unknown"
                triggered.append(
                    (f"smart_fail:{dev}", f"SMART health check failed on {dev}")
                )

    if battery:
        if battery.get("ac_online") is False:
            triggered.append(("ac_offline", "AC power disconnected (running on battery)"))
        pct = battery.get("percent")
        if pct is not None and pct <= thresholds["battery_threshold"]:
            triggered.append(("battery_low", f"Battery low: {pct}%"))

    if mounts:
        for m in mounts:
            if m.get("healthy") is False:
                mpath = m.get("path") or "unknown"
                triggered.append((f"mount_unhealthy:{mpath}", f"Mount unhealthy: {mpath}"))

    webhook_url = get_setting(settings.db_path, "webhook_url") or settings.n8n_webhook_url
    webhook_enabled = get_setting(settings.db_path, "webhook_enabled", "false") == "true"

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
                logger.warning("Failed to deliver Telegram alert")
        if webhook_url and (webhook_enabled or settings.n8n_webhook_url):
            try:
                await send_webhook(
                    webhook_url=webhook_url,
                    event_type="alert",
                    message=msg,
                )
            except WebhookError:
                logger.warning("Failed to deliver webhook alert")
        sent_messages.append(msg)

    return sent_messages
