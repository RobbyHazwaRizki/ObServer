from __future__ import annotations

import os
import pytest
from fastapi.testclient import TestClient

# Ensure module-level import of app.main succeeds during test collection
os.environ.setdefault("APP_ENV", "test")

from app.config import Settings
from app.main import create_app


def test_config_fail_fast_in_production() -> None:
    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(app_env="production", session_secret="short")

    with pytest.raises(ValueError, match="DOCKER_PROXY_URL"):
        Settings(
            app_env="production",
            session_secret="a" * 32,
            docker_proxy_url="not-a-url",
        )


def test_production_docs_disabled_and_health_ok(tmp_path) -> None:
    db_file = str(tmp_path / "observer.db")
    cfg = Settings(
        app_env="production",
        session_secret="a" * 32,
        secure_cookies=False,
        db_path=db_file,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"
        assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]

        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404


def test_auth_setup_and_protected_endpoints(tmp_path) -> None:
    db_file = str(tmp_path / "observer.db")
    cfg = Settings(
        app_env="production",
        session_secret="b" * 32,
        secure_cookies=False,
        db_path=db_file,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # Protected endpoints require auth
        assert client.get("/api/metrics/current").status_code == 401
        assert client.get("/api/containers").status_code == 401

        # Initial setup
        assert client.get("/api/setup/status").json() == {"needs_setup": True}
        setup_resp = client.post(
            "/api/setup",
            json={"username": "admin", "password": "strongpassword123"},
        )
        assert setup_resp.status_code == 201
        assert client.get("/api/setup/status").json() == {"needs_setup": False}

        # Second setup must be rejected
        second_setup = client.post(
            "/api/setup",
            json={"username": "admin2", "password": "strongpassword123"},
        )
        assert second_setup.status_code == 403

        # Login
        login_resp = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "strongpassword123"},
        )
        assert login_resp.status_code == 200
        csrf_token = login_resp.json()["csrf_token"]
        assert "observer_session" in client.cookies

        # Authenticated GET works
        metrics_resp = client.get("/api/metrics/current")
        assert metrics_resp.status_code == 200
        assert "cpu_percent" in metrics_resp.json()

        # POST without CSRF is rejected
        assert client.post("/api/alerts/test").status_code == 403

        # Logout with CSRF clears session
        logout_resp = client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert logout_resp.status_code == 200
        assert client.get("/api/metrics/current").status_code == 401
