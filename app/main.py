from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.alerts.rules import evaluate_alerts
from app.alerts.telegram import TelegramAlertError, send_telegram_message
from app.collector.docker_stats import DockerProxyError, list_containers
from app.collector.system import collect_system_metrics
from app.config import Settings, get_settings
from app.database import cleanup_retention, db_session, init_db
from app.routers import auth, metrics, setup
from app.routers import settings as settings_router
from app.security.auth import get_current_user, require_csrf

STATIC_DIR = Path(__file__).resolve().parent / "static"


async def _collector_loop(cfg: Settings) -> None:
    tick = 0
    while True:
        try:
            data = collect_system_metrics()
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
                if tick % 20 == 0:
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

            containers: list[dict[str, Any]] | None = None
            try:
                containers = await list_containers(cfg.docker_proxy_url, timeout=2.0)
            except DockerProxyError:
                containers = None

            await evaluate_alerts(cfg, data, containers)
        except Exception:
            pass
        tick += 1
        await asyncio.sleep(cfg.metrics_interval_seconds)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    is_prod = cfg.app_env == "production"

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db(cfg.db_path)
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
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    application.include_router(setup.router)
    application.include_router(auth.router)
    application.include_router(metrics.router)
    application.include_router(settings_router.router)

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

    return application


app = create_app()
