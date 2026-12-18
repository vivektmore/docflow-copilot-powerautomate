"""Initial document flow schema and least-privilege Postgres role.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_message_id", sa.String(length=160), nullable=True, unique=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("source_channel", sa.String(length=32), nullable=False, server_default="outlook"),
        sa.Column("sender_email", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("subject", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("doc_type", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("target_library", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("missing_fields_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("sharepoint_path", sa.String(length=260), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sharepoint_files",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_id", sa.Integer(), sa.ForeignKey("documents.id"), nullable=False, unique=True
        ),
        sa.Column("library_name", sa.String(length=80), nullable=False),
        sa.Column("file_path", sa.String(length=260), nullable=False, unique=True),
        sa.Column("columns_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("filed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("approver_email", sa.String(length=160), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id"), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("model", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'docflow_rw') THEN
                    CREATE ROLE docflow_rw NOLOGIN;
                END IF;
            END$$;
            """
        )
        op.execute(
            "GRANT SELECT, INSERT, UPDATE ON documents, sharepoint_files, approvals TO docflow_rw"
        )
        op.execute("GRANT SELECT, INSERT ON audit_log TO docflow_rw")
        op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO docflow_rw")


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("approvals")
    op.drop_table("sharepoint_files")
    op.drop_table("documents")
