from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.alerts.rules import evaluate_alerts
from app.alerts.telegram import TelegramAlertError, send_telegram_message
from app.alerts.webhook import WebhookError, send_webhook
from app.collector.battery import collect_battery
from app.collector.disk_health import collect_disk_health, latest_disk_health
from app.collector.docker_stats import DockerProxyError, list_containers
from app.collector.events import (
    detect_unclean_shutdown,
    notify_unclean_shutdown,
    record_unclean_shutdown,
)
from app.collector.mounts import check_mounts, parse_monitored_mounts
from app.collector.system import collect_system_metrics
from app.config import Settings, get_settings
from app.database import (
    cleanup_retention,
    db_session,
    get_setting,
    init_db,
    update_heartbeat,
)
from app.routers import auth, metrics, setup, totp
from app.routers import settings as settings_router
from app.security.auth import get_current_user, require_csrf

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


async def _collector_loop(cfg: Settings) -> None:
    tick = 0
    while True:
        tick += 1
        try:
            data = collect_system_metrics()
            battery = collect_battery(cfg.power_supply_dir)
        except Exception:
            data = None
            battery = None

        if data is not None:
            try:
                with db_session(cfg.db_path) as conn:
                    conn.execute(
                        """
                        INSERT INTO metrics (cpu_percent, ram_percent, disk_percent, swap_percent, temp_celsius)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            data["cpu_percent"],
                            data["ram_percent"],
                            data["disk_percent"],
                            data["swap_percent"],
                            data["temp_celsius"],
                        ),
                    )
            except Exception:
                logger.warning("Failed to insert metrics sample", exc_info=True)

        try:
            update_heartbeat(cfg.db_path)
        except Exception:
            logger.warning("Failed to update heartbeat", exc_info=True)

        if tick % 20 == 0:
            try:
                with db_session(cfg.db_path) as conn:
                    conn.execute(
                        """
                        INSERT INTO metrics_hourly (hour_timestamp, cpu_avg, ram_avg, disk_avg)
                        SELECT strftime('%Y-%m-%d %H:00:00', 'now'),
                               AVG(cpu_percent), AVG(ram_percent), AVG(disk_percent)
                        FROM metrics
                        WHERE timestamp >= datetime('now', '-1 hour')
                        ON CONFLICT(hour_timestamp) DO UPDATE SET
                            cpu_avg = excluded.cpu_avg,
                            ram_avg = excluded.ram_avg,
                            disk_avg = excluded.disk_avg
                        """
                    )
                cleanup_retention(cfg.db_path)
            except Exception:
                logger.warning("Failed hourly aggregation or retention cleanup", exc_info=True)

        containers: list[dict[str, Any]] | None = None
        try:
            containers = await list_containers(cfg.docker_proxy_url, timeout=2.0)
        except DockerProxyError:
            containers = None

        disk_health = latest_disk_health(cfg.db_path)
        mounts = check_mounts(parse_monitored_mounts(cfg.monitored_mounts))
        if tick % 4 == 0:
            try:
                disk_health = collect_disk_health(
                    cfg.db_path, cfg.smart_report_path
                )
            except Exception:
                logger.warning("Failed to collect SMART disk health", exc_info=True)

        if data is not None:
            try:
                await evaluate_alerts(
                    cfg,
                    data,
                    containers,
                    disk_health=disk_health,
                    mounts=mounts,
                    battery=battery,
                )
            except Exception:
                logger.warning("Failed to evaluate alerts", exc_info=True)

        await asyncio.sleep(cfg.metrics_interval_seconds)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    is_prod = cfg.app_env == "production"

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db(cfg.db_path)

        unclean = detect_unclean_shutdown(
            cfg.db_path,
            cfg.metrics_interval_seconds,
            cfg.boot_report_path,
        )
        if unclean is not None:
            record_unclean_shutdown(cfg.db_path, unclean)
            asyncio.create_task(notify_unclean_shutdown(cfg, unclean))

        with db_session(cfg.db_path) as conn:
            conn.execute(
                "INSERT INTO events (event_type, message) VALUES (?, ?)",
                ("boot", "ObServer started"),
            )
        task: asyncio.Task[None] | None = None
        if cfg.app_env != "test":
            task = asyncio.create_task(_collector_loop(cfg))
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            with db_session(cfg.db_path) as conn:
                conn.execute(
                    "INSERT INTO events (event_type, message) VALUES (?, ?)",
                    ("shutdown_clean", "ObServer stopped gracefully"),
                )

    application = FastAPI(
        title="ObServer",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=lifespan,
    )

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: cfg

    @application.middleware("http")
    async def security_headers_middleware(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
            "object-src 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    application.include_router(setup.router)
    application.include_router(auth.router)
    application.include_router(metrics.router)
    application.include_router(settings_router.router)
    application.include_router(totp.router)

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/containers")
    async def containers(
        _: dict[str, Any] = Depends(get_current_user),
        app_cfg: Settings = Depends(get_settings),
    ) -> dict[str, list[dict[str, Any]]]:
        try:
            items = await list_containers(app_cfg.docker_proxy_url)
        except DockerProxyError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        return {"containers": items}

    @application.post("/api/alerts/test")
    async def test_alert(
        _: dict[str, Any] = Depends(require_csrf),
        app_cfg: Settings = Depends(get_settings),
    ) -> dict[str, str]:
        try:
            await send_telegram_message(
                bot_token=app_cfg.telegram_bot_token,
                chat_id=app_cfg.telegram_chat_id,
                text="ObServer: Test alert connection successful.",
            )
        except TelegramAlertError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc
        return {"status": "ok", "message": "Test alert sent"}

    @application.post("/api/alerts/webhook/test")
    async def test_webhook(
        _: dict[str, Any] = Depends(require_csrf),
        settings: Settings = Depends(get_settings),
    ) -> dict[str, str]:
        url = get_setting(settings.db_path, "webhook_url")
        enabled = get_setting(settings.db_path, "webhook_enabled", "false") == "true"
        if not url or not enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Webhook is not configured",
            )
        try:
            await send_webhook(
                url,
                {
                    "source": "observer",
                    "event": "test",
                    "message": "ObServer webhook test",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        except WebhookError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Webhook failed",
            )
        return {"status": "ok", "message": "Test webhook sent"}

    return application


app = create_app()
