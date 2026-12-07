from __future__ import annotations

import os
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENV", "test")

from app.config import Settings
from app.main import create_app
from app.security.auth import clear_failed_attempts


def _make_client(tmp_path) -> TestClient:
    cfg = Settings(
        app_env="production",
        session_secret="s" * 32,
        secure_cookies=False,
        db_path=str(tmp_path / "sec.db"),
    )
    return TestClient(create_app(cfg))


def test_all_protected_endpoints_return_401_without_auth(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        for path in [
            "/api/metrics/current",
            "/api/metrics/history?range=1h",
            "/api/disks",
            "/api/containers",
            "/api/events",
            "/api/settings",
        ]:
            assert client.get(path).status_code == 401

        assert client.put("/api/settings", json={}).status_code == 401
        assert client.post("/api/alerts/test").status_code == 401


def test_login_rate_limit_lockout(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        client.post(
            "/api/setup",
            json={"username": "admin", "password": "strongpassword123"},
        )
        for _ in range(5):
            resp = client.post(
                "/api/auth/login",
                json={"username": "admin", "password": "wrongpassword"},
            )
            assert resp.status_code == 401

        locked = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "wrongpassword"},
        )
        assert locked.status_code == 429
    clear_failed_attempts("testclient")


def test_metrics_history_disks_events_and_settings_flow(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        client.post(
            "/api/setup",
            json={"username": "admin", "password": "strongpassword123"},
        )
        login_res = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "strongpassword123"},
        )
        csrf = login_res.json()["csrf_token"]

        assert client.get("/api/metrics/history?range=1h").status_code == 200
        assert client.get("/api/disks").status_code == 200
        assert client.get("/api/events").status_code == 200
        assert client.get("/api/settings").status_code == 200

        # PUT /api/settings without CSRF -> 403
        payload = {
            "ram_threshold": 90.0,
            "disk_threshold": 88.0,
            "temp_threshold": 82.0,
            "alert_cooldown_seconds": 600.0,
        }
        assert client.put("/api/settings", json=payload).status_code == 403
        assert (
            client.put(
                "/api/settings",
                json=payload,
                headers={"X-CSRF-Token": csrf},
            ).status_code
            == 200
        )
