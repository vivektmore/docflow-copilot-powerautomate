"""Postgres Testcontainers test verifying migrations and append-only audit_log role."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from testcontainers.postgres import PostgresContainer

from docflow.bootstrap import bootstrap
from docflow.config import Settings
from docflow.db import build_engine, build_session_factory, session_scope


@pytest.mark.postgres
def test_postgres_bootstrap_and_least_privilege_role() -> None:
    with PostgresContainer("postgres:16-alpine") as pg:
        admin_url = pg.get_connection_url().replace("postgresql+psycopg2", "postgresql+psycopg")
        app_url = admin_url.replace(f"{pg.username}:{pg.password}", "docflow_app:pg-test-app-pw")
        cfg = Settings(
            provider="fake",
            sharepoint_backend="local",
            database_url_admin=admin_url,
            database_url_app=app_url,
            postgres_app_password="pg-test-app-pw",
        )
        bootstrap(cfg)

        app_engine = build_engine(cfg.effective_app_database_url)
        try:
            with app_engine.connect() as conn:
                count = conn.execute(text("SELECT count(*) FROM documents")).scalar_one()
                assert count >= 1
            with (
                pytest.raises(SQLAlchemyError),
                session_scope(build_session_factory(app_engine)) as s,
            ):
                s.execute(text("DELETE FROM audit_log"))
        finally:
            app_engine.dispose()
