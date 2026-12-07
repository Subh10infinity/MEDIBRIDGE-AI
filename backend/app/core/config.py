from functools import lru_cache
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "MediBridge AI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite:///./medibridge.db"

    JWT_SECRET_KEY: str = "dev-only-change-this-secret-key-before-production-32bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Configurable stockout risk classification thresholds (Days of Stock)
    RISK_CRITICAL_DAYS: float = 3.0
    RISK_HIGH_DAYS: float = 7.0
    RISK_MEDIUM_DAYS: float = 14.0
    EXPIRY_WARNING_DAYS: int = 45

    SIMULATION_SEED: int = 42
    OPENAI_API_KEY: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_secret_in_prod(cls, v: str) -> str:
        if len(v) < 16:
            raise ValueError("JWT_SECRET_KEY must be at least 16 characters.")
        return v


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if (
        settings.ENVIRONMENT.lower() == "production"
        and "dev-only-change-this" in settings.JWT_SECRET_KEY
    ):
        raise RuntimeError("Insecure default JWT_SECRET_KEY cannot be used in production.")
    return settings
