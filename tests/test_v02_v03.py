from __future__ import annotations

import json
import os
import pyotp
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENV", "test")

from app.collector.battery import collect_battery
from app.collector.disk_health import collect_disk_health, latest_disk_health
from app.collector.events import detect_unclean_shutdown, record_unclean_shutdown
from app.collector.mounts import check_mounts
from app.config import Settings
from app.database import db_session, init_db
from app.main import create_app


def test_battery_and_mounts_collectors(tmp_path) -> None:
    ps_dir = tmp_path / "power_supply"
    bat = ps_dir / "BAT0"
    ac = ps_dir / "AC"
    bat.mkdir(parents=True)
    ac.mkdir(parents=True)
    (bat / "type").write_text("Battery\n", encoding="utf-8")
    (bat / "capacity").write_text("78\n", encoding="utf-8")
    (bat / "status").write_text("Discharging\n", encoding="utf-8")
    (ac / "type").write_text("Mains\n", encoding="utf-8")
    (ac / "online").write_text("0\n", encoding="utf-8")

    result = collect_battery(str(ps_dir))
    assert result == {"percent": 78, "status": "Discharging", "ac_online": False}

    existing_dir = tmp_path / "mount_ok"
    existing_dir.mkdir()
    missing_dir = tmp_path / "mount_missing"
    mounts = check_mounts([str(existing_dir), str(missing_dir)])
    assert mounts[0]["healthy"] is True
    assert mounts[1]["healthy"] is False


def test_smart_and_unclean_shutdown_detection(tmp_path) -> None:
    db_file = str(tmp_path / "v02.db")
    init_db(db_file)

    smart_file = tmp_path / "smart.json"
    smart_file.write_text(
        json.dumps(
            {
                "devices": [
                    {
                        "device": "/dev/sda",
                        "data": {
                            "smart_status": {"passed": True},
                            "temperature": {"current": 36},
                            "power_on_time": {"hours": 1200},
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    items = collect_disk_health(db_file, str(smart_file))
    assert len(items) == 1
    assert items[0]["health_status"] == "healthy"
    latest = latest_disk_health(db_file)
    assert latest[0]["device"] == "/dev/sda"
    assert latest[0]["temperature_celsius"] == 36.0

    boot_file = tmp_path / "boot.json"
    boot_file.write_text(json.dumps({"state": "running"}), encoding="utf-8")
    unclean = detect_unclean_shutdown(db_file, 15, str(boot_file))
    assert unclean is not None
    record_unclean_shutdown(db_file, unclean)
    with db_session(db_file) as conn:
        row = conn.execute(
            "SELECT event_type FROM events WHERE event_type = 'unclean_shutdown'"
        ).fetchone()
        assert row is not None


def test_totp_2fa_and_webhook_settings(tmp_path) -> None:
    db_file = str(tmp_path / "v03.db")
    cfg = Settings(
        app_env="production",
        session_secret="c" * 32,
        secure_cookies=False,
        db_path=db_file,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        client.post(
            "/api/setup",
            json={"username": "admin", "password": "strongpassword123"},
        )
        login_res = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "strongpassword123"},
        )
        csrf = login_res.json()["csrf_token"]

        # Webhook settings & test
        assert client.post("/api/alerts/webhook/test", headers={"X-CSRF-Token": csrf}).status_code == 400
        upd = client.put(
            "/api/settings",
            json={
                "ram_threshold": 85.0,
                "disk_threshold": 85.0,
                "temp_threshold": 80.0,
                "battery_threshold": 20.0,
                "alert_cooldown_seconds": 600.0,
                "webhook_url": "https://n8n.local/webhook/test",
                "webhook_enabled": True,
            },
            headers={"X-CSRF-Token": csrf},
        )
        assert upd.status_code == 200
        assert client.get("/api/settings").json()["webhook_configured"] is True

        # 2FA enable -> confirm -> login -> verify-2fa -> disable
        assert client.get("/api/2fa/status").json() == {"enabled": False}
        enable_res = client.post(
            "/api/2fa/enable",
            json={"current_password": "strongpassword123"},
            headers={"X-CSRF-Token": csrf},
        )
        assert enable_res.status_code == 200
        secret = enable_res.json()["secret"]

        code = pyotp.TOTP(secret).now()
        confirm_res = client.post(
            "/api/2fa/confirm",
            json={"current_password": "strongpassword123", "code": code},
            headers={"X-CSRF-Token": csrf},
        )
        assert confirm_res.status_code == 200
        assert confirm_res.json() == {"enabled": True}

        # Logout and login again -> must require 2FA
        client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        step1 = client.post(
            "/api/auth/login",
            json={"username": "admin", "password": "strongpassword123"},
        )
        assert step1.status_code == 200
        assert step1.json()["status"] == "2fa_required"
        challenge = step1.json()["challenge_token"]

        step2 = client.post(
            "/api/auth/verify-2fa",
            json={"challenge_token": challenge, "code": pyotp.TOTP(secret).now()},
        )
        assert step2.status_code == 200
        new_csrf = step2.json()["csrf_token"]
        assert client.get("/api/2fa/status").json() == {"enabled": True}

        disable_res = client.post(
            "/api/2fa/disable",
            json={"current_password": "strongpassword123"},
            headers={"X-CSRF-Token": new_csrf},
        )
        assert disable_res.status_code == 200
        assert disable_res.json() == {"enabled": False}
