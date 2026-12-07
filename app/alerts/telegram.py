from __future__ import annotations

import httpx


class TelegramAlertError(Exception):
    """Raised when sending a Telegram alert fails without exposing the bot token."""


async def send_telegram_message(
    bot_token: str,
    chat_id: str,
    text: str,
    timeout: float = 5.0,
) -> None:
    if not bot_token or not chat_id:
        raise TelegramAlertError("Telegram bot token or chat ID is not configured")

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                raise TelegramAlertError(
                    f"Telegram API returned status {resp.status_code}"
                )
    except TelegramAlertError:
        raise
    except httpx.HTTPError as exc:
        # Never include the request URL or bot token in the raised error message
        raise TelegramAlertError("Failed to connect to Telegram API") from exc
