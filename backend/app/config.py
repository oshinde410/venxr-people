"""Application settings, read from environment variables (or a local .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = ""
    jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef"
    jwt_expire_hours: int = 12
    allowed_email_domain: str = ""
    cors_origins: str = "http://localhost:5173"
    demo_mode: bool = False
    demo_password: str = ""
    google_client_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = "Venxr People"
    smtp_starttls: bool = True
    smtp_ssl: bool = False

    # Upload limits
    max_receipt_bytes: int = 5 * 1024 * 1024
    max_policy_bytes: int = 15 * 1024 * 1024
    max_photo_bytes: int = 2 * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def effective_database_url(self) -> str:
        url = self.database_url or "sqlite:///./venxr_dev.db"
        # Render/Heroku style URLs use postgres:// — SQLAlchemy needs an explicit driver.
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and (settings.jwt_secret.startswith("dev-only") or len(settings.jwt_secret) < 32):
        raise RuntimeError("JWT_SECRET must be set to a random string of at least 32 characters in production")
    return settings
