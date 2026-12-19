"""Settings fail fast on unsafe production or live-backend configuration."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from docflow.config import Settings, find_project_dir


def test_local_defaults_start_and_hide_secrets() -> None:
    cfg = Settings(_env_file=None)  # type: ignore[call-arg]
    assert cfg.app_env == "local"
    assert "dcf_local" not in repr(cfg)


def test_production_refuses_public_default_keys() -> None:
    with pytest.raises(ValidationError, match="CONNECTOR_API_KEY"):
        Settings(_env_file=None, app_env="production")  # type: ignore[call-arg]


def test_production_starts_with_real_keys() -> None:
    cfg = Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="production",
        connector_api_key="k" * 32,
        postgres_app_password="p" * 32,
    )
    assert cfg.connector_api_key.get_secret_value() == "k" * 32


def test_graph_backend_requires_m365_credentials() -> None:
    with pytest.raises(ValidationError, match="M365_CLIENT_SECRET"):
        Settings(_env_file=None, sharepoint_backend="graph")  # type: ignore[call-arg]


def test_azure_provider_requires_endpoint_and_key() -> None:
    with pytest.raises(ValidationError, match="AZURE_FOUNDRY_API_KEY"):
        Settings(_env_file=None, provider="azure_foundry")  # type: ignore[call-arg]


def test_project_files_are_found_from_the_working_directory_or_the_checkout(tmp_path: Path) -> None:
    assert (find_project_dir(tmp_path) / "migrations").is_dir()
    (tmp_path / "alembic.ini").touch()
    assert find_project_dir(tmp_path) == tmp_path
