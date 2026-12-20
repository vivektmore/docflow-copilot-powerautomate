"""SQLAlchemy 2.0 ORM models and Pydantic request/response DTOs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class DocumentRecord(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_message_id: Mapped[str | None] = mapped_column(
        String(160), nullable=True, unique=True, index=True
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="outlook")
    sender_email: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)

    doc_type: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    target_library: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Intake/ManualReview"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="manual_review")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    missing_fields_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    sharepoint_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class SharePointFile(Base):
    __tablename__ = "sharepoint_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), nullable=False, unique=True
    )
    library_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(String(260), nullable=False, unique=True)
    columns_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    filed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ApprovalRecord(Base):
    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    approver_email: Mapped[str] = mapped_column(String(160), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


# --- Pydantic DTOs ---


class ClassifyDocumentRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=200)
    content_text: str = Field(..., min_length=1, max_length=20000)
    sender_email: str = Field(default="", max_length=160)
    subject: str = Field(default="", max_length=240)
    source_channel: str = Field(default="outlook", max_length=32)
    source_message_id: str | None = Field(default=None, max_length=160)


class CompleteFieldsRequest(BaseModel):
    document_ref: str = Field(..., max_length=64)
    fields: dict[str, Any] = Field(..., min_length=1)
    submitted_by: str = Field(default="teams-user@swanvik-group.example.com", max_length=160)


class ApproveDocumentRequest(BaseModel):
    document_ref: str = Field(..., max_length=64)
    approved: bool
    approver_email: str = Field(..., min_length=3, max_length=160)
    comment: str = Field(default="", max_length=500)


class FilingOutcome(BaseModel):
    document_id: int
    status: str
    doc_type: str
    confidence: float
    target_library: str
    duplicate: bool = False
    extracted_metadata: dict[str, Any] = Field(default_factory=dict)
    missing_fields: list[str] = Field(default_factory=list)
    requires_approval: bool = False
    sharepoint_path: str | None = None
    adaptive_card: dict[str, Any] | None = None
    latency_ms: int = 0
    estimated_cost_usd: float = 0.0
