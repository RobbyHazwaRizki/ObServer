from __future__ import annotations

from urllib.parse import urlparse

import httpx


class WebhookError(Exception):
    """Raised when sending an outbound webhook fails without leaking the URL."""


def validate_webhook_url(webhook_url: str) -> str:
    url = webhook_url.strip()
    if not url:
        raise ValueError("Webhook URL cannot be empty")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Webhook URL must be a valid http or https URL")
    return url


async def send_webhook(
    webhook_url: str,
    payload_or_event: dict[str, object] | str,
    message: str | None = None,
    timeout: float = 5.0,
) -> None:
    try:
        url = validate_webhook_url(webhook_url)
    except ValueError as exc:
        raise WebhookError(str(exc)) from exc

    if isinstance(payload_or_event, dict):
        payload = payload_or_event
    else:
        payload = {
            "source": "observer",
            "event_type": payload_or_event,
            "message": message or "",
        }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code >= 400:
                raise WebhookError(f"Webhook endpoint returned status {resp.status_code}")
    except WebhookError:
        raise
    except httpx.HTTPError as exc:
        raise WebhookError("Failed to connect to webhook endpoint") from exc


send_n8n_webhook = send_webhook
