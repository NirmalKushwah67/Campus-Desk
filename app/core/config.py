from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_SECRET_PREFIXES = ("change-this", "placeholder", "your-", "changeme")


class Settings(BaseSettings):
    """Application settings loaded from the .env file."""

    app_name: str = "Campus Desk"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/campusdesk"
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    ai_provider: str = "gemini"
    ai_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    ollama_url: str = "http://localhost:11434"
    upload_dir: str = str(Path(__file__).resolve().parents[2] / "uploads")
    max_upload_size_bytes: int = 2 * 1024 * 1024  # 2 MB

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Hosts such as Neon give postgresql:// URLs; this project uses psycopg 3
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        cleaned = value.strip()
        lowered = cleaned.lower()
        if len(cleaned) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        if any(marker in lowered for marker in INSECURE_SECRET_PREFIXES):
            raise ValueError("SECRET_KEY cannot be a placeholder value")
        return cleaned


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
