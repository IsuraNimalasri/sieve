import logging
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
import structlog


class Settings(BaseSettings):
    """Central configuration for the Python Gateway."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="GATEWAY_",
        extra="ignore",
    )

    # Server
    service_name: str = "sieve-gateway-python"
    host: str = "0.0.0.0"
    port: int = 8030
    log_level: str = "INFO"

    # 1. Authentication (JWT / API Keys)
    jwt_secret: str = Field(default="change-me-in-production", min_length=8)
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "sieve-auth"
    jwt_audience: str = "sieve-gateway"

    # 3. Rate Limiting (defaults per tier, e.g. "20/minute")
    rate_limit_free: str = "20/minute"
    rate_limit_pro: str = "200/minute"
    rate_limit_admin: str = "1000/minute"

    # 5. Downstream Routing Targets
    default_upstream_url: str = "http://127.0.0.1:9000"
    upstream_timeout_seconds: float = 30.0

    # API Keys -> "user_id:role:tier"
    api_keys: dict[str, str] = Field(
        default_factory=lambda: {
            "sk-dev-admin-key": "admin_1:admin:admin",
            "sk-dev-basic-key": "user_1:basic:free",
        }
    )
@lru_cache
def get_settings() -> Settings:
    """Cached settings instance so env files are parsed once at startup."""
    return Settings()


def configure_logging(log_level: str = "INFO") -> None:
    """Sets up structured JSON logging across the application and Uvicorn."""
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, log_level.upper(), logging.INFO),
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )