from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def collect_battery(
    power_supply_dir: str = "/sys/class/power_supply",
) -> dict[str, Any] | None:
    base = Path(power_supply_dir)
    if not base.is_dir():
        return None

    battery_percent: int | None = None
    battery_status: str | None = None
    ac_online: bool | None = None

    try:
        entries = list(base.iterdir())
    except OSError:
        return None

    for entry in entries:
        if not entry.is_dir():
            continue
        supply_type = _read_text(entry / "type")
        if supply_type == "Battery":
            cap_str = _read_text(entry / "capacity")
            if cap_str is not None:
                try:
                    battery_percent = int(cap_str)
                except ValueError:
                    logger.debug("Invalid battery capacity value: %s", cap_str)
            battery_status = _read_text(entry / "status") or "Unknown"
        elif supply_type == "Mains":
            online_str = _read_text(entry / "online")
            if online_str in {"0", "1"}:
                ac_online = online_str == "1"

    if battery_percent is None and ac_online is None:
        return None

    return {
        "percent": battery_percent,
        "status": battery_status or "Unknown",
        "ac_online": ac_online,
    }


collect_battery_status = collect_battery
