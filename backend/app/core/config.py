"""Application settings loaded from environment variables and `.env`."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for the VIGIL backend service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "VIGIL"
    app_version: str = "1.0.0"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    # Policy & Audit Engine
    default_policy_version: str = "v1.0.0"
    ml_enabled: bool = False
    ml_backend: Literal["auto", "deberta", "baseline"] = "auto"
    ml_model_name: str = "microsoft/deberta-v3-base"
    ml_model_version: str = "unconfigured"
    ml_model_dir: str = "ml/models/deberta_v3_compliance"
    ml_baseline_model_path: str = "ml/models/baseline_tfidf_logreg.joblib"
    ml_calibration_config_path: str = "ml/evaluation/calibration_config.json"
    ml_confidence_threshold: float = 0.75
    ml_review_threshold: float = 0.45
    ml_context_window: int = 2
    ml_batch_size: int = 16

    # Database & Async Queue
    storage_backend: Literal["memory", "database"] = "memory"
    database_url: str = "postgresql+psycopg://vigil:vigil_dev_password@localhost:5432/vigil"
    database_auto_create: bool = False
    database_echo: bool = False
    database_pool_size: int = 10
    database_max_overflow: int = 20
    redis_url: str = "redis://localhost:6379/0"
    job_store_backend: Literal["memory", "redis"] = "memory"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = False
    celery_task_eager_propagates: bool = False
    celery_max_retries: int = 3
    celery_retry_backoff_seconds: int = 2
    async_job_ttl_seconds: int = 86400

    # CORS
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://localhost:3000",
    ]

    @field_validator("api_v1_prefix")
    @classmethod
    def _normalize_api_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api/v1"

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return normalized

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        raise ValueError("cors_origins must be a comma-separated string or list of strings")

    @model_validator(mode="after")
    def _validate_thresholds(self) -> "Settings":
        if not (0.0 <= self.ml_review_threshold <= self.ml_confidence_threshold <= 1.0):
            raise ValueError(
                "Thresholds must satisfy 0.0 <= ml_review_threshold <= ml_confidence_threshold <= 1.0"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
