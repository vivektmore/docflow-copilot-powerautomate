"""Idempotent migrations, Postgres least-privilege role setup, and synthetic seed."""

from __future__ import annotations


from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from docflow.config import PROJECT_DIR, Settings
from docflow.db import build_engine, build_session_factory, session_scope
from docflow.models import Base, DocumentRecord
from docflow.providers import FakeFoundryProvider
from docflow.service import DocFlowService
from docflow.sharepoint import LocalSharePointClient


def run_migrations(database_url: str) -> None:
    if database_url.startswith("sqlite"):
        engine = build_engine(database_url)
        Base.metadata.create_all(engine)
        engine.dispose()
        return

    cfg = Config(str(PROJECT_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(PROJECT_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


def ensure_postgres_app_role(engine: Engine, app_password: str) -> None:
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'docflow_app'")).scalar()
        verb = "ALTER" if exists else "CREATE"
        stmt = sql.SQL("{} ROLE docflow_app WITH LOGIN PASSWORD {}").format(
            sql.SQL(verb),
            sql.Literal(app_password),
        )
        conn.exec_driver_sql(stmt.as_string())
        conn.execute(text("GRANT docflow_rw TO docflow_app"))


def seed_initial_documents(session_factory: sessionmaker[Session], settings: Settings) -> None:
    from docflow.models import ClassifyDocumentRequest

    with session_scope(session_factory) as session:
        existing = session.scalar(select(DocumentRecord.id).limit(1))
        if existing is not None:
            return

    svc = DocFlowService(
        session_factory=session_factory,
        provider=FakeFoundryProvider(),
        sharepoint=LocalSharePointClient(),
        settings=settings,
    )
    svc.classify_and_process(
        ClassifyDocumentRequest(
            filename="inv-2026-1001.pdf",
            subject="Invoice INV-2026-1001 from Northstar Supplies",
            sender_email="billing@northstar.example.com",
            source_message_id="seed-msg-001",
            content_text=(
                "Invoice Number: INV-2026-1001\n"
                "Vendor: Northstar Office Supplies\n"
                "Total USD: $2,450.00\n"
                "Due Date: 2026-12-30\n"
                "Cost Center: CC-OPS-200"
            ),
        )
    )


def bootstrap(settings: Settings) -> None:
    run_migrations(settings.database_url_admin)
    admin_engine = build_engine(settings.database_url_admin)
    try:
        ensure_postgres_app_role(admin_engine, settings.postgres_app_password.get_secret_value())
        factory = build_session_factory(admin_engine)
        seed_initial_documents(factory, settings)
    finally:
        admin_engine.dispose()
