from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator


def get_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_USER_COLUMN_MIGRATIONS = (
    ("totp_secret_enc", "ALTER TABLE users ADD COLUMN totp_secret_enc TEXT"),
    ("totp_pending_enc", "ALTER TABLE users ADD COLUMN totp_pending_enc TEXT"),
    ("totp_enabled", "ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0"),
)


def _migrate_user_columns(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    for column, ddl in _USER_COLUMN_MIGRATIONS:
        if column not in columns:
            conn.execute(ddl)


def init_db(db_path: str) -> None:
    parent = os.path.dirname(db_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    with db_session(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                csrf_token TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL DEFAULT (datetime('now')),
                cpu_percent REAL NOT NULL,
                ram_percent REAL NOT NULL,
                disk_percent REAL NOT NULL,
                swap_percent REAL NOT NULL DEFAULT 0,
                temp_celsius REAL
            );

            CREATE TABLE IF NOT EXISTS metrics_hourly (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hour_timestamp TEXT NOT NULL UNIQUE,
                cpu_avg REAL NOT NULL,
                ram_avg REAL NOT NULL,
                disk_avg REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS disk_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device TEXT NOT NULL,
                mountpoint TEXT,
                health_status TEXT NOT NULL,
                smart_status TEXT,
                temperature_celsius REAL,
                power_on_hours INTEGER,
                reallocated_sectors INTEGER,
                pending_sectors INTEGER,
                checked_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_disk_health_device
                ON disk_health(device, checked_at);
            CREATE INDEX IF NOT EXISTS idx_disk_health_checked
                ON disk_health(checked_at);

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                ip_address TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS pending_2fa (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )

        # Migrations for databases created by the v0.1 build.
        _migrate_user_columns(conn)



def cleanup_retention(db_path: str) -> None:
    """Delete expired rows according to v0.1 retention policy."""
    with db_session(db_path) as conn:
        conn.execute("DELETE FROM metrics WHERE timestamp < datetime('now', '-7 days')")
        conn.execute(
            "DELETE FROM metrics_hourly WHERE hour_timestamp < datetime('now', '-90 days')"
        )
        conn.execute("DELETE FROM events WHERE created_at < datetime('now', '-365 days')")
        conn.execute(
            "DELETE FROM audit_log WHERE created_at < datetime('now', '-365 days')"
        )
        conn.execute("DELETE FROM disk_health WHERE checked_at < datetime('now', '-90 days')")
        conn.execute("DELETE FROM sessions WHERE expires_at <= datetime('now')")
        conn.execute("DELETE FROM pending_2fa WHERE expires_at <= datetime('now')")


def get_setting(db_path: str, key: str, default: str | None = None) -> str | None:
    with db_session(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(db_path: str, key: str, value: str) -> None:
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = datetime('now')
            """,
            (key, value),
        )


def get_latest_event(db_path: str, event_type: str) -> str | None:
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT created_at FROM events WHERE event_type = ? ORDER BY id DESC LIMIT 1",
            (event_type,),
        ).fetchone()
    return row["created_at"] if row else None


def record_event(db_path: str, event_type: str, message: str) -> int:
    with db_session(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO events (event_type, message) VALUES (?, ?)",
            (event_type, message),
        )
        return int(cursor.lastrowid or 0)


def update_heartbeat(db_path: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    set_setting(db_path, "last_heartbeat", stamp)


def parse_timestamp(value: str | None) -> datetime | None:
    """Parse a UTC timestamp written by SQLite's datetime('now')."""
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc)
