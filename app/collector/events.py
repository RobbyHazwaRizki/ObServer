from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from app.alerts.telegram import TelegramAlertError, send_telegram_message
from app.alerts.webhook import WebhookError, send_webhook
from app.config import Settings
from app.database import db_session, get_setting

logger = logging.getLogger(__name__)


def detect_unclean_shutdown(
    db_path: str,
    interval_seconds: int,
    boot_report_path: str,
) -> dict[str, Any] | None:
    report_file = Path(boot_report_path)
    if report_file.is_file():
        try:
            data = json.loads(report_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("state") == "running":
                return {
                    "reason": "host-helper reported previous state=running",
                    "timestamp": data.get("timestamp"),
                }
        except (OSError, ValueError):
            logger.debug("Could not read boot report at %s", boot_report_path)

    with db_session(db_path) as conn:
        last_event = conn.execute(
            """
            SELECT event_type, created_at FROM events
            WHERE event_type IN ('boot', 'shutdown_clean', 'unclean_shutdown')
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
        if last_event and last_event["event_type"] == "boot":
            return {
                "reason": "Previous session had no clean shutdown event",
                "timestamp": last_event["created_at"],
            }
    return None


def record_unclean_shutdown(db_path: str, info: dict[str, Any]) -> None:
    reason = info.get("reason") or "Previous session ended unexpectedly"
    with db_session(db_path) as conn:
        conn.execute(
            "INSERT INTO events (event_type, message) VALUES (?, ?)",
            ("unclean_shutdown", f"Unclean shutdown detected: {reason}"),
        )


async def notify_unclean_shutdown(cfg: Settings, info: dict[str, Any]) -> None:
    reason = info.get("reason") or "Previous session ended unexpectedly"
    msg = f"ObServer Alert: Unclean shutdown detected ({reason})"

    if cfg.telegram_bot_token and cfg.telegram_chat_id:
        try:
            await send_telegram_message(
                bot_token=cfg.telegram_bot_token,
                chat_id=cfg.telegram_chat_id,
                text=msg,
            )
        except TelegramAlertError:
            logger.warning("Failed to send unclean shutdown Telegram alert")

    webhook_url = get_setting(cfg.db_path, "webhook_url") or cfg.n8n_webhook_url
    webhook_enabled = get_setting(cfg.db_path, "webhook_enabled", "false") == "true"
    if webhook_url and (webhook_enabled or cfg.n8n_webhook_url):
        try:
            await send_webhook(webhook_url, "unclean_shutdown", msg)
        except WebhookError:
            logger.warning("Failed to send unclean shutdown webhook alert")
