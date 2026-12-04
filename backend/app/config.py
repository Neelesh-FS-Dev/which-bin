from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET = "dev-only-secret-change-me"  # noqa: S105 - dev placeholder, refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://postgres@127.0.0.1:5432/whichbin_dev"
    redis_url: str = "redis://127.0.0.1:6379/0"
    device_hash_secret: SecretStr = SecretStr(DEV_SECRET)
    cors_origins: list[str] = Field(default_factory=list)
    trust_proxy_headers: bool = False
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_max_overflow: int = Field(default=10, ge=0, le=200)
    log_level: str = "INFO"
    data_dir: Path = REPO_ROOT / "data"
    schema_path: Path = REPO_ROOT / "schemas" / "region-rules.schema.json"

    # Rate limits: requests allowed per window (fixed windows in Redis).
    rl_search_ip_min: int = 120
    rl_search_device_min: int = 60
    rl_product_device_min: int = 60
    rl_challenge_ip_min: int = 10
    rl_report_device_hour: int = 5
    rl_report_ip_hour: int = 20

    challenge_bits: int = Field(default=16, ge=12, le=24)
    challenge_ttl_s: int = 600
    search_cache_ttl_s: int = 900
    product_found_ttl_s: int = 7 * 86400
    product_not_found_ttl_s: int = 3600

    off_base_url: str = "https://world.openfoodfacts.org"
    off_contact: str = ""
    off_timeout_s: float = 3.0

    sentry_dsn: str | None = None
    otel_exporter_otlp_endpoint: str | None = None

    @model_validator(mode="after")
    def _production_guards(self) -> Settings:
        if self.app_env == "production":
            if self.device_hash_secret.get_secret_value() == DEV_SECRET:
                raise ValueError("DEVICE_HASH_SECRET must be set in production")
            if not self.off_contact:
                raise ValueError("OFF_CONTACT must be set in production (Open Food Facts User-Agent)")
            if "*" in self.cors_origins:
                raise ValueError("CORS_ORIGINS must not contain '*'")
        return self


def get_settings() -> Settings:
    return Settings()
