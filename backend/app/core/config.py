"""Application configuration loaded from environment variables.

No secret is committed to source control.  Local development reads ``.env``
(git-ignored); production is expected to provide the same variables through the
process environment or a secret manager.
"""
from __future__ import annotations

import secrets
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Education"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Database -------------------------------------------------------------
    database_url: str = "postgresql+psycopg://postgres@127.0.0.1:5433/ecc_dev"
    db_echo: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # Authentication -------------------------------------------------------
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    allow_insecure_dev_secret: bool = True

    # HTTP -----------------------------------------------------------------
    cors_origins: str = "http://localhost:3000,http://localhost:8080"
    trusted_hosts: str = "*"
    rate_limit_enabled: bool = True
    login_rate_limit_per_minute: int = 10
    sensitive_rate_limit_per_minute: int = 30

    # AI (optional) --------------------------------------------------------
    ai_provider: str = "deterministic"  # deterministic | openai_compatible | disabled
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: int = 20

    # Demo data ------------------------------------------------------------
    # Keep disabled by default for safety; enable explicitly for local dev only.
    seed_demo_data: bool = False
    demo_password: str = "Demo1234!"

    @field_validator("jwt_secret")
    @classmethod
    def _validate_secret(cls, value: str) -> str:
        # Empty secret is resolved at runtime so we can enforce production safety.
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def ai_enabled(self) -> bool:
        return self.ai_provider != "disabled" and bool(
            self.ai_provider == "deterministic" or self.ai_api_key
        )

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"  # json or console

    @property
    def log_level_enum(self) -> int:
        import logging
        return getattr(logging, self.log_level.upper(), logging.INFO)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def resolve_jwt_secret(cfg: Settings) -> str:
    """Return a usable JWT secret or fail fast in production."""
    if cfg.jwt_secret:
        if len(cfg.jwt_secret) < 32 and cfg.is_production:
            raise RuntimeError("JWT_SECRET must be at least 32 characters in production.")
        return cfg.jwt_secret
    if cfg.is_production:
        raise RuntimeError("JWT_SECRET is required in production.")
    if not cfg.allow_insecure_dev_secret:
        raise RuntimeError("JWT_SECRET is required when allow_insecure_dev_secret=false.")
    # Ephemeral dev secret: safe for local use, never for production.
    return secrets.token_urlsafe(48)


settings = get_settings()
settings.jwt_secret = resolve_jwt_secret(settings)
