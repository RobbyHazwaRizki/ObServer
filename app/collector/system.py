from __future__ import annotations

import logging
import time
from typing import Any

import psutil

logger = logging.getLogger(__name__)


def _read_temperature() -> float | None:
    try:
        temps = psutil.sensors_temperatures()
    except (AttributeError, NotImplementedError):
        return None
    if not temps:
        return None
    for entries in temps.values():
        if entries:
            return round(float(entries[0].current), 1)
    return None


def collect_system_metrics() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    try:
        swap_percent = round(float(psutil.swap_memory().percent), 1)
    except Exception:
        swap_percent = 0.0
    disk = psutil.disk_usage("/")
    net = psutil.net_io_counters()
    uptime_seconds = int(time.time() - psutil.boot_time())

    return {
        "cpu_percent": round(float(psutil.cpu_percent(interval=0.1)), 1),
        "ram_percent": round(float(mem.percent), 1),
        "ram_used_mb": round(mem.used / (1024 * 1024), 1),
        "ram_total_mb": round(mem.total / (1024 * 1024), 1),
        "swap_percent": swap_percent,
        "disk_percent": round(float(disk.percent), 1),
        "net_rx_bytes": int(net.bytes_recv) if net else 0,
        "net_tx_bytes": int(net.bytes_sent) if net else 0,
        "temp_celsius": _read_temperature(),
        "uptime_seconds": uptime_seconds,
    }


def collect_disks() -> list[dict[str, Any]]:
    disks: list[dict[str, Any]] = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except PermissionError:
            logger.debug("Skipping inaccessible mountpoint %s", part.mountpoint)
            continue
        disks.append(
            {
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(usage.total / (1024**3), 2),
                "used_gb": round(usage.used / (1024**3), 2),
                "free_gb": round(usage.free / (1024**3), 2),
                "percent": round(float(usage.percent), 1),
            }
        )
    return disks
