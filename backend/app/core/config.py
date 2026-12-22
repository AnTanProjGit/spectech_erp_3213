import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from sqlalchemy.engine import make_url
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "SpecialTech AI ERP API"
    app_version: str = "1.5.0"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # PostgreSQL 15+/17+ async connection string
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/buildingmachinedb"
    )
    sql_echo: bool = False

    # Ephemeral random fallback in dev if JWT_SECRET_KEY is unset in environment
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )

    bootstrap_setup_token: str = ""
    gemini_api_key: str = ""
    local_llm_base_url: str = "http://127.0.0.1:11434/v1"
    local_llm_api_key: str = ""
    allow_local_network_probes: bool = False
    onec_probe_urls: list[str] = Field(default_factory=list)
    telemetry_probe_urls: list[str] = Field(default_factory=list)
    glonass_api_token: str = ""
    onec_api_secret: str = ""

    upload_dir: str = "./uploads"
    frontend_dist_dir: str = "../dist"

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        self.app_env = self.app_env.strip().lower()
        if self.app_env != "production":
            return self
        if len(self.jwt_secret_key.strip().encode("utf-8")) < 32:
            raise ValueError("Production requires an explicit JWT_SECRET_KEY of at least 32 bytes")
        if "database_url" not in self.model_fields_set:
            raise ValueError("Production requires an explicit DATABASE_URL")
        database = make_url(self.database_url)
        if database.password in {"postgres", "<PASSWORD>"}:
            raise ValueError("Production DATABASE_URL must use deployment credentials")
        if self.bootstrap_setup_token.strip():
            raise ValueError("Production requires BOOTSTRAP_SETUP_TOKEN to be empty")
        if "cors_origins" not in self.model_fields_set or any(
            not origin.startswith("https://") or "*" in origin for origin in self.cors_origins
        ):
            raise ValueError("Production requires explicit HTTPS CORS origins or an empty list")
        return self

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def dist_path(self) -> Path:
        return Path(self.frontend_dist_dir).resolve()


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.jwt_secret_key:
        settings.jwt_secret_key = secrets.token_urlsafe(32)
    return settings
