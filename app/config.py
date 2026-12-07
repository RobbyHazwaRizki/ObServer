from __future__ import annotations

import os
from functools import lru_cache
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()


class Settings(BaseModel):
    app_env: str = Field(default="production")
    bind_host: str = Field(default="127.0.0.1")
    bind_port: int = Field(default=8080, ge=1, le=65535)
    session_secret: str = Field(default="")
    secure_cookies: bool = Field(default=True)
    db_path: str = Field(default="/data/observer.db")
    docker_proxy_url: str = Field(default="http://docker-socket-proxy:2375")
    telegram_bot_token: str = Field(default="")
    telegram_chat_id: str = Field(default="")
    metrics_interval_seconds: int = Field(default=15, ge=1, le=3600)

    @field_validator("app_env")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        val = v.strip().lower()
        if val not in {"production", "development", "test"}:
            raise ValueError("APP_ENV must be one of: production, development, test")
        return val

    @field_validator("docker_proxy_url")
    @classmethod
    def validate_docker_proxy_url(cls, v: str) -> str:
        parsed = urlparse(v.strip())
        if parsed.scheme not in {"http", "https", "tcp"} or not parsed.netloc:
            raise ValueError("DOCKER_PROXY_URL must be a valid http/https/tcp URL with host")
        return v.strip().rstrip("/")

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        if self.app_env == "production":
            if not self.session_secret or len(self.session_secret.strip()) < 32:
                raise ValueError(
                    "SESSION_SECRET must be set and at least 32 characters in production mode"
                )
        return self


def load_settings() -> Settings:
    return Settings(
        app_env=os.getenv("APP_ENV", "production"),
        bind_host=os.getenv("BIND_HOST", "127.0.0.1"),
        bind_port=int(os.getenv("BIND_PORT", "8080")),
        session_secret=os.getenv("SESSION_SECRET", ""),
        secure_cookies=os.getenv("SECURE_COOKIES", "true").strip().lower() in {"1", "true", "yes"},
        db_path=os.getenv("DB_PATH", "/data/observer.db"),
        docker_proxy_url=os.getenv("DOCKER_PROXY_URL", "http://docker-socket-proxy:2375"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        metrics_interval_seconds=int(os.getenv("METRICS_INTERVAL_SECONDS", "15")),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
