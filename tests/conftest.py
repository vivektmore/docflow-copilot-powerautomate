"""Shared fixtures for docflow-copilot-powerautomate tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from docflow.api import create_app
from docflow.config import Settings
from docflow.db import build_engine, build_session_factory
from docflow.models import Base
from docflow.providers import FakeFoundryProvider
from docflow.service import DocFlowService
from docflow.sharepoint import LocalSharePointClient


@pytest.fixture()
def settings() -> Settings:
    return Settings(
        provider="fake",
        sharepoint_backend="local",
        database_url_admin="sqlite:///:memory:",
        database_url_app="sqlite:///:memory:",
        connector_api_key="test-connector-key",
    )


@pytest.fixture()
def sqlite_engine() -> Iterator[Engine]:
    engine = build_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(sqlite_engine: Engine) -> sessionmaker[Session]:
    return build_session_factory(sqlite_engine)


@pytest.fixture()
def service(session_factory: sessionmaker[Session], settings: Settings) -> DocFlowService:
    return DocFlowService(
        session_factory=session_factory,
        provider=FakeFoundryProvider(),
        sharepoint=LocalSharePointClient(),
        settings=settings,
    )


@pytest.fixture()
def api_client(tmp_path: Path, settings: Settings) -> Iterator[TestClient]:
    db_file = tmp_path / "docflow_test.db"
    cfg = settings.model_copy(
        update={
            "database_url_admin": f"sqlite:///{db_file}",
            "database_url_app": f"sqlite:///{db_file}",
        }
    )
    engine = build_engine(cfg.effective_app_database_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    app = create_app(
        settings=cfg,
        provider=FakeFoundryProvider(),
        sharepoint=LocalSharePointClient(),
    )
    with TestClient(app) as client:
        yield client
