from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "SmartPrinter"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    public_web_url: str = "http://localhost:5173"
    backend_public_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security & JWT
    jwt_secret_key: str = "dev-insecure-change-me-in-production-64-bytes-minimum-key-smartprinter"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    csrf_enabled: bool = False
    require_https: bool = False
    document_encryption_key: str = ""

    # Database
    database_url: str = "sqlite:///./smartprinter_dev.db"

    # Redis
    redis_url: str = ""

    # Storage
    storage_backend: str = "local"
    local_storage_dir: str = "./storage_data"
    static_web_dir: str = ""
    seed_demo_shop: bool = False
    expose_dev_verification_code: bool = False
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    # Document Validation & Retention
    max_upload_size_mb: int = 25
    default_retention_hours: int = 24
    retention_sweep_interval_seconds: int = 300
    clamav_host: str = ""
    clamav_port: int = 3310

    # SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@smartprinter.local"
    smtp_use_tls: bool = True

    # Rate Limiting
    rate_limit_requests_per_minute: int = 120
    upload_rate_limit_per_minute: int = 30

    # Initial Platform Admin
    platform_admin_email: str = "admin@smartprinter.in"
    platform_admin_password: str = "ChangeMeAdmin123!"
    platform_admin_name: str = "Platform Administrator"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_db_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+psycopg://", 1)
            if v.startswith("postgresql://"):
                return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.local_storage_dir)
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
