from __future__ import annotations

from typing import Any

import httpx


class DockerProxyError(Exception):
    """Raised when Docker socket proxy cannot be reached or returns an error."""


async def list_containers(proxy_url: str, timeout: float = 3.0) -> list[dict[str, Any]]:
    base_url = proxy_url.rstrip("/")
    if base_url.startswith("tcp://"):
        base_url = "http://" + base_url[len("tcp://") :]

    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=timeout) as client:
            resp = await client.get("/containers/json", params={"all": "true"})
            resp.raise_for_status()
            raw_containers = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise DockerProxyError("Docker proxy is unavailable") from exc

    containers: list[dict[str, Any]] = []
    for item in raw_containers:
        names = item.get("Names") or []
        name = names[0].lstrip("/") if names else ""
        containers.append(
            {
                "id": (item.get("Id") or "")[:12],
                "name": name,
                "image": item.get("Image") or "",
                "state": item.get("State") or "",
                "status": item.get("Status") or "",
            }
        )
    return containers
