"""Runtime settings for Swanvik Document Flow Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


class Settings(BaseSettings):
    """Configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    provider: Literal["fake", "ollama", "azure_foundry"] = "fake"
    sharepoint_backend: Literal["local", "graph"] = "local"

    database_url_admin: str = "sqlite:///./docflow.db"
    database_url_app: str = ""
    postgres_app_password: str = "local-app-pw"  # noqa: S105

    connector_api_key: str = "dcf_local_development_key_not_secret"

    azure_foundry_endpoint: str = ""
    azure_foundry_api_key: str = ""
    azure_foundry_deployment: str = "gpt-4o-mini"
    azure_foundry_api_version: str = "2024-10-21"

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"

    m365_tenant_id: str = ""
    m365_client_id: str = ""
    m365_client_secret: str = ""
    sharepoint_site_id: str = ""

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"

    input_cost_per_million: float = 0.15
    output_cost_per_million: float = 0.60

    @property
    def effective_app_database_url(self) -> str:
        return self.database_url_app or self.database_url_admin
