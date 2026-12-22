"""Core document classification, missing-field elicitation, approval, and filing service."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from docflow.config import Settings
from docflow.db import session_scope
from docflow.errors import DocumentStateError, ProviderError, UnauthorizedError
from docflow.filing_rules import (
    MANUAL_REVIEW_LIBRARY,
    build_approval_card,
    build_missing_fields_card,
    evaluate_filing_policy,
)
from docflow.log_setup import configure_logging as configure_logging
from docflow.models import (
    ApprovalRecord,
    ApproveDocumentRequest,
    AuditLog,
    ClassifyDocumentRequest,
    CompleteFieldsRequest,
    DocumentRecord,
    FilingOutcome,
    utcnow,
)
from docflow.providers import FoundryProvider
from docflow.sharepoint import SharePointClient

logger = logging.getLogger("docflow")


def _log_outcome(event: str, outcome: FilingOutcome) -> None:
    """Log a finished step by ids and results only, never names, fields or document text."""
    logger.info(
        event,
        extra={
            "fields": {
                "document_id": outcome.document_id,
                "status": outcome.status,
                "doc_type": outcome.doc_type,
                "duplicate": outcome.duplicate,
                "latency_ms": outcome.latency_ms,
                "estimated_cost_usd": outcome.estimated_cost_usd,
            }
        },
    )


def verify_connector_api_key(provided: str | None, expected: str) -> None:
    if not provided or not hmac.compare_digest(provided.strip(), expected):
        raise UnauthorizedError("Invalid or missing X-API-Key header.")


def document_ref(doc: DocumentRecord) -> str:
    """Identifies the document and the details a card was shown with.

    Document numbers start again when the database is recreated, so the number alone could match
    a different document.
    """
    shown = [doc.content_hash, doc.filename, doc.status, doc.target_library, doc.metadata_json]
    return hashlib.sha256(json.dumps(shown).encode("utf-8")).hexdigest()


def _require_current_card(doc: DocumentRecord, ref: str) -> None:
    if not hmac.compare_digest(document_ref(doc).encode(), ref.encode()):
        raise DocumentStateError("This card is out of date. Nothing was changed.")


def open_card(doc: DocumentRecord) -> dict[str, Any] | None:
    """The Adaptive Card a document is waiting on, if any."""
    if doc.status == "needs_info":
        return build_missing_fields_card(
            doc.id,
            document_ref(doc),
            doc.filename,
            doc.doc_type,
            json.loads(doc.missing_fields_json),
        )
    if doc.status == "awaiting_approval":
        return build_approval_card(
            doc.id,
            document_ref(doc),
            doc.filename,
            doc.doc_type,
            doc.target_library,
            json.loads(doc.metadata_json),
        )
    return None


class DocFlowService:
    """Coordinates classification, validation, missing-field completion, approvals, and filing."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        provider: FoundryProvider,
        sharepoint: SharePointClient,
        settings: Settings,
    ) -> None:
        self._sessions = session_factory
        self._provider = provider
        self._sharepoint = sharepoint
        self._settings = settings

    # Each step is logged after its transaction commits, so the log never claims a change
    # that was rolled back.
    def classify_and_process(self, req: ClassifyDocumentRequest) -> FilingOutcome:
        outcome = self._classify_and_process(req)
        _log_outcome("document_classified", outcome)
        return outcome

    def complete_missing_fields(
        self, document_id: int, req: CompleteFieldsRequest
    ) -> FilingOutcome:
        outcome = self._complete_missing_fields(document_id, req)
        _log_outcome("document_fields_completed", outcome)
        return outcome

    def approve_document(self, document_id: int, req: ApproveDocumentRequest) -> FilingOutcome:
        outcome = self._approve_document(document_id, req)
        _log_outcome("document_approval_decided", outcome)
        return outcome

    def _classify_and_process(self, req: ClassifyDocumentRequest) -> FilingOutcome:
        t0 = time.perf_counter()
        content_hash = hashlib.sha256(req.content_text.strip().encode("utf-8")).hexdigest()

        with session_scope(self._sessions) as session:
            existing = self._find_duplicate(session, req.source_message_id, content_hash)
            if existing is not None:
                return self._record_to_outcome(
                    existing,
                    duplicate=True,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )

            try:
                ext = self._provider.classify_and_extract(
                    req.filename, req.subject, req.content_text
                )
            except ProviderError as exc:
                # The type only: an upstream message could quote the document.
                error = type(exc.__cause__ or exc).__name__
                logger.warning(
                    "provider_failed",
                    extra={"fields": {"provider": self._provider.name, "error": error}},
                )
                doc = DocumentRecord(
                    source_message_id=req.source_message_id,
                    content_hash=content_hash,
                    source_channel=req.source_channel,
                    sender_email=req.sender_email,
                    subject=req.subject,
                    filename=req.filename,
                    content_text=req.content_text,
                    doc_type="unknown",
                    confidence=0.0,
                    target_library=MANUAL_REVIEW_LIBRARY,
                    status="manual_review",
                )
                session.add(doc)
                session.flush()
                session.add(
                    AuditLog(
                        document_id=doc.id,
                        event_type="provider_error_manual_review",
                        provider=self._provider.name,
                        details_json=json.dumps({"error": str(exc)}),
                    )
                )
                return self._record_to_outcome(
                    doc, latency_ms=int((time.perf_counter() - t0) * 1000)
                )

            decision = evaluate_filing_policy(ext.doc_type, ext.confidence, ext.metadata)
            doc = DocumentRecord(
                source_message_id=req.source_message_id,
                content_hash=content_hash,
                source_channel=req.source_channel,
                sender_email=req.sender_email,
                subject=req.subject,
                filename=req.filename,
                content_text=req.content_text,
                doc_type=ext.doc_type,
                confidence=ext.confidence,
                target_library=decision.target_library,
                status=decision.status,
                metadata_json=json.dumps(ext.metadata, sort_keys=True),
                missing_fields_json=json.dumps(decision.missing_fields),
            )
            session.add(doc)
            session.flush()

            if decision.status == "ready_to_file":
                sp_path = self._sharepoint.file_document(
                    session,
                    doc.id,
                    decision.target_library,
                    doc.filename,
                    doc.content_text,
                    ext.metadata,
                )
                doc.status = "filed"
                doc.sharepoint_path = sp_path

            latency_ms = int((time.perf_counter() - t0) * 1000)
            cost_usd = self._estimate_cost(ext.prompt_tokens, ext.completion_tokens)
            session.add(
                AuditLog(
                    document_id=doc.id,
                    event_type="classify_and_route",
                    provider=self._provider.name,
                    model=ext.model or self._provider.model_name,
                    latency_ms=latency_ms,
                    prompt_tokens=ext.prompt_tokens,
                    completion_tokens=ext.completion_tokens,
                    estimated_cost_usd=cost_usd,
                    details_json=json.dumps({"status": doc.status, "library": doc.target_library}),
                )
            )
            return self._record_to_outcome(doc, latency_ms=latency_ms, cost_usd=cost_usd)

    def _complete_missing_fields(
        self, document_id: int, req: CompleteFieldsRequest
    ) -> FilingOutcome:
        t0 = time.perf_counter()
        with session_scope(self._sessions) as session:
            doc = session.get(DocumentRecord, document_id, with_for_update=True)
            if doc is None:
                raise KeyError(f"Document {document_id} not found")
            if doc.status != "needs_info":
                raise DocumentStateError(
                    f"Document {document_id} is in status '{doc.status}', not 'needs_info'."
                )
            _require_current_card(doc, req.document_ref)

            merged: dict[str, Any] = json.loads(doc.metadata_json)
            merged.update(req.fields)
            decision = evaluate_filing_policy(doc.doc_type, doc.confidence, merged)

            doc.metadata_json = json.dumps(merged, sort_keys=True)
            doc.missing_fields_json = json.dumps(decision.missing_fields)
            doc.status = decision.status
            doc.updated_at = utcnow()

            if decision.status == "ready_to_file":
                doc.sharepoint_path = self._sharepoint.file_document(
                    session, doc.id, decision.target_library, doc.filename, doc.content_text, merged
                )
                doc.status = "filed"

            session.add(
                AuditLog(
                    document_id=doc.id,
                    event_type="fields_completed",
                    details_json=json.dumps(
                        {"submitted_by": req.submitted_by, "status": doc.status}
                    ),
                )
            )
            return self._record_to_outcome(doc, latency_ms=int((time.perf_counter() - t0) * 1000))

    def _approve_document(self, document_id: int, req: ApproveDocumentRequest) -> FilingOutcome:
        t0 = time.perf_counter()
        with session_scope(self._sessions) as session:
            doc = session.get(DocumentRecord, document_id, with_for_update=True)
            if doc is None:
                raise KeyError(f"Document {document_id} not found")
            if doc.status != "awaiting_approval":
                raise DocumentStateError(
                    f"Document {document_id} is in status '{doc.status}', not 'awaiting_approval'."
                )
            _require_current_card(doc, req.document_ref)

            session.add(
                ApprovalRecord(
                    document_id=doc.id,
                    approved=req.approved,
                    approver_email=req.approver_email,
                    comment=req.comment,
                )
            )
            metadata: dict[str, Any] = json.loads(doc.metadata_json)
            if req.approved:
                doc.sharepoint_path = self._sharepoint.file_document(
                    session, doc.id, doc.target_library, doc.filename, doc.content_text, metadata
                )
                doc.status = "filed"
            else:
                doc.status = "rejected"
            doc.updated_at = utcnow()

            session.add(
                AuditLog(
                    document_id=doc.id,
                    event_type="approval_decision",
                    details_json=json.dumps(
                        {"approved": req.approved, "approver": req.approver_email}
                    ),
                )
            )
            return self._record_to_outcome(doc, latency_ms=int((time.perf_counter() - t0) * 1000))

    def _find_duplicate(
        self, session: Session, source_message_id: str | None, content_hash: str
    ) -> DocumentRecord | None:
        if source_message_id:
            by_msg = session.scalar(
                select(DocumentRecord).where(DocumentRecord.source_message_id == source_message_id)
            )
            if by_msg is not None:
                return by_msg
        return session.scalar(
            select(DocumentRecord).where(DocumentRecord.content_hash == content_hash)
        )

    def _record_to_outcome(
        self,
        doc: DocumentRecord,
        duplicate: bool = False,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
    ) -> FilingOutcome:
        metadata: dict[str, Any] = json.loads(doc.metadata_json)
        missing: list[str] = json.loads(doc.missing_fields_json)
        return FilingOutcome(
            document_id=doc.id,
            status=doc.status,
            doc_type=doc.doc_type,
            confidence=doc.confidence,
            target_library=doc.target_library,
            duplicate=duplicate,
            extracted_metadata=metadata,
            missing_fields=missing,
            requires_approval=(doc.status == "awaiting_approval"),
            sharepoint_path=doc.sharepoint_path,
            adaptive_card=open_card(doc),
            latency_ms=latency_ms,
            estimated_cost_usd=cost_usd,
        )

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        in_cost = (prompt_tokens / 1_000_000) * self._settings.input_cost_per_million
        out_cost = (completion_tokens / 1_000_000) * self._settings.output_cost_per_million
        return round(in_cost + out_cost, 6)
