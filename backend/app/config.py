"""Environment-based configuration (Pydantic Settings)."""
from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (parent of backend/) — .env is expected there when using a single root .env
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE if _ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Backend
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")  # Comma-separated; use * for dev

    # Upload limits
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")  # 10MB
    allowed_extensions: str = Field(default=".log,.txt", alias="ALLOWED_EXTENSIONS")

    # OpenRouter (for later phases)
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_model: str = Field(default="openai/gpt-4o-mini", alias="OPENROUTER_MODEL")
    openrouter_timeout_s: int = Field(default=60, alias="OPENROUTER_TIMEOUT_S")

    # Database (PostgreSQL)
    database_url: str = Field(
        default="postgresql+asyncpg://copilot:copilot@localhost:5433/copilot",
        alias="DATABASE_URL",
    )

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/1", alias="REDIS_URL")

    # JWT Auth
    jwt_secret_key: str = Field(default="change-me-in-production-use-openssl-rand-hex-32", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=60, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")

    # S3-compatible (for later phases)
    s3_endpoint_url: str | None = Field(default=None, alias="S3_ENDPOINT_URL")
    s3_bucket_name: str = Field(default="devops-incident-copilot-logs", alias="S3_BUCKET_NAME")
    s3_access_key_id: str = Field(default="", alias="S3_ACCESS_KEY_ID")
    s3_secret_access_key: str = Field(default="", alias="S3_SECRET_ACCESS_KEY")
    s3_region: str = Field(default="us-east-1", alias="S3_REGION")

    @property
    def cors_origins_list(self) -> list[str]:
        """Parsed CORS origins (* or list of origins)."""
        raw = (self.cors_origins or "*").strip()
        if raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def allowed_extensions_list(self) -> list[str]:
        """Parsed list of allowed file extensions (e.g. ['.log', '.txt'])."""
        return [x.strip().lower() for x in self.allowed_extensions.split(",") if x.strip()]

    @property
    def celery_broker_url(self) -> str:
        """Redis URL for Celery broker."""
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        """Redis URL for Celery result backend."""
        return self.redis_url


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return application settings (cached)."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
