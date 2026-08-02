"""
Central settings object. Values are read from the environment (.env in local
dev, real environment variables in Railway / Render / Docker in production).
Nothing here is a placeholder value that silently "pretends" to work — if a
key is missing, downstream code is expected to check for it and skip that
provider/source rather than fail the whole ingestion run.
"""
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/crisisboard"

    # Cache
    redis_url: str = "redis://localhost:6379/0"

    # AI providers
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    google_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"

    # Ingestion
    ingest_interval_minutes: int = 5
    reliefweb_appname: str = "crisisboard"

    # Auth
    jwt_secret: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 1440

    # CORS
    allowed_origins: str = "http://localhost:3000"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def ai_providers_enabled(self) -> List[str]:
        enabled = []
        if self.anthropic_api_key:
            enabled.append("anthropic")
        if self.openai_api_key:
            enabled.append("openai")
        if self.google_api_key:
            enabled.append("google")
        return enabled


settings = Settings()
