"""Runtime settings for Swanvik Document Flow Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
STATIC_DIR = PACKAGE_DIR / "static"


def find_project_dir(working_dir: Path) -> Path:
    """Folder with alembic.ini, migrations/ and evals/: the working directory, else the checkout.

    In the container the package is installed in site-packages, away from those files.
    """
    if (working_dir / "alembic.ini").is_file():
        return working_dir
    return PACKAGE_DIR.parents[1]


PROJECT_DIR = find_project_dir(Path.cwd())

# Public local-only defaults; production refuses to start with them.
LOCAL_CONNECTOR_API_KEY = "dcf_local_development_key_not_secret"
LOCAL_DB_APP_PASSWORD = "local-app-pw"  # noqa: S105


class Settings(BaseSettings):
    """Configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["local", "production"] = "local"
    provider: Literal["fake", "ollama", "azure_foundry"] = "fake"
    sharepoint_backend: Literal["local", "graph"] = "local"

    database_url_admin: str = "sqlite:///./docflow.db"
    database_url_app: str = ""
    postgres_app_password: SecretStr = SecretStr(LOCAL_DB_APP_PASSWORD)

    connector_api_key: SecretStr = SecretStr(LOCAL_CONNECTOR_API_KEY)

    azure_foundry_endpoint: str = ""
    azure_foundry_api_key: SecretStr = SecretStr("")
    azure_foundry_deployment: str = "gpt-4o-mini"
    azure_foundry_api_version: str = "2024-10-21"

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"

    m365_tenant_id: str = ""
    m365_client_id: str = ""
    m365_client_secret: SecretStr = SecretStr("")
    sharepoint_site_id: str = ""

    # Kill switch: true stops new automatic classification and filing without a redeploy.
    automation_paused: bool = False
    rate_limit_per_minute: int = Field(default=60, ge=1, le=10000)
    # Reverse proxies in front of the app that append to X-Forwarded-For (Azure Container Apps
    # ingress = 1). 0 ignores the header, so a client cannot spoof its rate-limit key.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"

    input_cost_per_million: float = 0.15
    output_cost_per_million: float = 0.60

    @property
    def effective_app_database_url(self) -> str:
        return self.database_url_app or self.database_url_admin

    @model_validator(mode="after")
    def _fail_fast_on_unsafe_settings(self) -> Settings:
        problems: list[str] = []
        if self.app_env == "production":
            if self.connector_api_key.get_secret_value() in ("", LOCAL_CONNECTOR_API_KEY):
                problems.append("CONNECTOR_API_KEY must be set to a non-default value")
            if self.postgres_app_password.get_secret_value() in ("", LOCAL_DB_APP_PASSWORD):
                problems.append("POSTGRES_APP_PASSWORD must be set to a non-default value")
        if self.provider == "azure_foundry" and not (
            self.azure_foundry_endpoint and self.azure_foundry_api_key.get_secret_value()
        ):
            problems.append("AZURE_FOUNDRY_ENDPOINT and AZURE_FOUNDRY_API_KEY are required")
        if self.sharepoint_backend == "graph" and not (
            self.m365_tenant_id
            and self.m365_client_id
            and self.m365_client_secret.get_secret_value()
            and self.sharepoint_site_id
        ):
            problems.append(
                "M365_TENANT_ID, M365_CLIENT_ID, M365_CLIENT_SECRET and SHAREPOINT_SITE_ID "
                "are required when SHAREPOINT_BACKEND=graph"
            )
        if problems:
            raise ValueError("Invalid settings: " + "; ".join(problems))
        return self
