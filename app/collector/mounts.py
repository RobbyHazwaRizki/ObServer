from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import psutil

logger = logging.getLogger(__name__)


def parse_monitored_mounts(monitored_mounts: str) -> list[str]:
    if not monitored_mounts or not monitored_mounts.strip():
        return []
    return [p.strip() for p in monitored_mounts.split(",") if p.strip()]


def check_mounts(paths: list[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for mount_path in paths:
        p = Path(mount_path)
        exists = p.is_dir()
        is_mount = os.path.ismount(mount_path) if exists else False
        readable = False
        free_gb: float | None = None
        total_gb: float | None = None

        if exists:
            try:
                with os.scandir(mount_path) as it:
                    next(it, None)
                readable = True
            except OSError:
                readable = False

            try:
                usage = psutil.disk_usage(mount_path)
                total_gb = round(usage.total / (1024**3), 2)
                free_gb = round(usage.free / (1024**3), 2)
            except OSError:
                logger.debug("Could not read disk usage for %s", mount_path)

        healthy = exists and readable
        results.append(
            {
                "path": mount_path,
                "mounted": is_mount,
                "healthy": healthy,
                "free_gb": free_gb,
                "total_gb": total_gb,
            }
        )
    return results
