import logging
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import quote_plus
from pydantic import Field, computed_field
from pathlib import Path
import structlog

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"

class Settings(BaseSettings):
    """Central configuration for the Python Gateway."""

    # model_config = SettingsConfigDict(
    #     env_file=".env",
    #     env_prefix="GATEWAY_",
    #     extra="ignore",
    # )

    model_config = SettingsConfigDict(
        env_file=(ROOT_ENV_PATH, ".env"),
        extra="ignore",
    )
    
    # Server
    service_name: str = Field(default="sieve-gateway-python", alias="GATEWAY_SERVICE_NAME")
    host: str = Field(default="0.0.0.0", alias="GATEWAY_HOST")
    port: int = Field(default=8030, alias="GATEWAY_PORT")
    log_level: str = Field(default="INFO", alias="GATEWAY_LOG_LEVEL")

    # PostgreSQL Components (all loaded from POSTGRES_* in .env)
    postgres_user: str = Field(..., alias="POSTGRES_USER")
    postgres_password: str = Field(..., alias="POSTGRES_PASSWORD")
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, alias="POSTGRES_PORT")
    postgres_db: str = Field(..., alias="POSTGRES_DB")

    @computed_field
    @property
    def database_url(self) -> str:
        encoded_pw = quote_plus(self.postgres_password)
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{encoded_pw}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # 1. Authentication (JWT / API Keys)
    jwt_secret: str = Field(..., min_length=16, alias="GATEWAY_JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", alias="GATEWAY_JWT_ALGORITHM")
    jwt_issuer: str = Field(default="sieve-auth", alias="GATEWAY_JWT_ISSUER")
    jwt_audience: str = Field(default="sieve-gateway", alias="GATEWAY_JWT_AUDIENCE")

    # 3. Rate Limiting (defaults per tier, e.g. "20/minute")
    rate_limit_free: str = Field(default="20/minute", alias="GATEWAY_RATE_LIMIT_FREE")
    rate_limit_pro: str = Field(default="200/minute", alias="GATEWAY_RATE_LIMIT_PRO")
    rate_limit_admin: str = Field(default="1000/minute", alias="GATEWAY_RATE_LIMIT_ADMIN")

    # 4. Downstream Routing Targets
    default_upstream_url: str = Field(default="http://127.0.0.1:9000", alias="GATEWAY_DEFAULT_UPSTREAM_URL")
    upstream_timeout_seconds: float = Field(default=30.0, alias="GATEWAY_UPSTREAM_TIMEOUT_SECONDS")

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