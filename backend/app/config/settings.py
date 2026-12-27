"""Application configuration using environment variables and relative paths."""

from functools import lru_cache
from pathlib import Path
import secrets
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve backend/ and project root dynamically without hardcoding usernames
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
_EPHEMERAL_JWT_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Centralized backend settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="AquaSense AI", alias="APP_NAME")
    app_version: str = Field(default="2.0.0-phase2", alias="APP_VERSION")
    app_env: str = Field(default="development", alias="APP_ENV")
    api_prefix: str = Field(default="/api", alias="API_PREFIX")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    water_quality_dataset_path: str = Field(
        default="../datasets/water_quality/CLEANED_combined_water_quality_by_district.xlsx",
        alias="WATER_QUALITY_DATASET_PATH",
    )
    water_quality_sheet_name: str = Field(
        default="CLE_combined_water_quality_by_d",
        alias="WATER_QUALITY_SHEET_NAME",
    )
    purification_dataset_path: str = Field(
        default="../datasets/purification_knowledge/AquaSense_AI_Master_Purification_Knowledge.csv",
        alias="PURIFICATION_DATASET_PATH",
    )
    dataset_backup_dir: str = Field(
        default="../datasets/backups",
        alias="DATASET_BACKUP_DIR",
    )
    reports_dir: str = Field(
        default="../reports",
        alias="REPORTS_DIR",
    )

    cors_origins: str = Field(
        default="http://localhost:5173",
        alias="CORS_ORIGINS",
    )

    # Phase 8 Authentication, RBAC, State Store (SQLite local / PostgreSQL prod) & Working Storage
    database_url: str = Field(default="", alias="DATABASE_URL")
    db_pool_min_size: int = Field(default=1, alias="DB_POOL_MIN_SIZE")
    db_pool_max_size: int = Field(default=5, alias="DB_POOL_MAX_SIZE")
    db_auto_migrate: bool = Field(default=True, alias="DB_AUTO_MIGRATE")
    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")
    supabase_storage_bucket: str = Field(default="aquasense-datasets", alias="SUPABASE_STORAGE_BUCKET")
    backup_retention_max: int = Field(default=20, alias="BACKUP_RETENTION_MAX")
    allow_baseline_reset: bool = Field(default=False, alias="ALLOW_BASELINE_RESET")
    sqlite_db_path: str = Field(
        default="app/data/aquasense_state.db",
        alias="SQLITE_DB_PATH",
    )
    working_datasets_dir: str = Field(
        default="../datasets/working",
        alias="WORKING_DATASETS_DIR",
    )
    models_meta_dir: str = Field(
        default="app/data/models_meta",
        alias="MODELS_META_DIR",
    )
    jwt_secret_key: str = Field(
        default=_EPHEMERAL_JWT_SECRET,
        alias="JWT_SECRET_KEY",
    )
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: str = Field(default="lax", alias="COOKIE_SAMESITE")
    max_upload_bytes: int = Field(default=10_485_760, alias="MAX_UPLOAD_BYTES")
    enable_chat_routes: Optional[bool] = Field(default=None, alias="ENABLE_CHAT_ROUTES")
    enable_training_routes: Optional[bool] = Field(default=None, alias="ENABLE_TRAINING_ROUTES")
    enable_shap: bool = Field(default=True, alias="ENABLE_SHAP")
    enable_api_docs: Optional[bool] = Field(default=None, alias="ENABLE_API_DOCS")
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    bootstrap_setup_secret: str = Field(default="", alias="BOOTSTRAP_SETUP_SECRET")
    bootstrap_admin_username: str = Field(default="", alias="BOOTSTRAP_ADMIN_USERNAME")
    bootstrap_admin_password: str = Field(default="", alias="BOOTSTRAP_ADMIN_PASSWORD")
    bootstrap_admin_email: str = Field(default="", alias="BOOTSTRAP_ADMIN_EMAIL")

    # Karnataka geographic bounding box for coordinate validation
    karnataka_lat_min: float = 11.5
    karnataka_lat_max: float = 18.6
    karnataka_lon_min: float = 74.0
    karnataka_lon_max: float = 78.6

    def resolve_path(self, configured_path: str) -> Path:
        """Resolve a relative path against backend/ directory safely."""
        p = Path(configured_path)
        if p.is_absolute():
            return p.resolve()
        return (BACKEND_DIR / p).resolve()

    @property
    def water_quality_path(self) -> Path:
        return self.resolve_path(self.water_quality_dataset_path)

    @property
    def purification_path(self) -> Path:
        return self.resolve_path(self.purification_dataset_path)

    @property
    def backup_dir_path(self) -> Path:
        return self.resolve_path(self.dataset_backup_dir)

    @property
    def sqlite_path(self) -> Path:
        return self.resolve_path(self.sqlite_db_path)

    @property
    def working_dir_path(self) -> Path:
        return self.resolve_path(self.working_datasets_dir)

    @property
    def models_meta_dir_path(self) -> Path:
        return self.resolve_path(self.models_meta_dir)

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    @property
    def chat_routes_enabled(self) -> bool:
        if self.enable_chat_routes is not None:
            return bool(self.enable_chat_routes)
        return not self.is_production

    @property
    def training_routes_enabled(self) -> bool:
        if self.enable_training_routes is not None:
            return bool(self.enable_training_routes)
        return not self.is_production

    @property
    def api_docs_enabled(self) -> bool:
        if self.enable_api_docs is not None:
            return bool(self.enable_api_docs)
        return not self.is_production

    def validate_production_security(self) -> None:
        """Fail fast when running in production with insecure or placeholder settings."""
        if not self.is_production:
            return
        secret = (self.jwt_secret_key or "").strip()
        lowered = secret.lower()
        if (
            secret == _EPHEMERAL_JWT_SECRET
            or len(secret) < 32
            or "your_" in lowered
            or "replace_with" in lowered
            or "changeme" in lowered
        ):
            raise RuntimeError(
                "Production startup blocked: JWT_SECRET_KEY must be an explicitly configured random secret of at least 32 characters."
            )
        if not self.cookie_secure:
            raise RuntimeError("Production startup blocked: COOKIE_SECURE must be true over HTTPS.")
        if self.cookie_samesite.strip().lower() not in {"lax", "strict", "none"}:
            raise RuntimeError("Production startup blocked: COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
