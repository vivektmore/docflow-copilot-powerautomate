"""Unit tests for DocFlowService workflows: dedup, missing fields, approvals, provider fallback."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from docflow.config import Settings
from docflow.errors import DocumentStateError, ProviderError
from docflow.log_setup import JsonFormatter
from docflow.models import (
    ApproveDocumentRequest,
    ClassifyDocumentRequest,
    CompleteFieldsRequest,
    FilingOutcome,
)
from docflow.providers import ExtractionResult
from docflow.service import DocFlowService
from docflow.sharepoint import LocalSharePointClient


def _ref(outcome: FilingOutcome) -> str:
    assert outcome.adaptive_card is not None
    return str(outcome.adaptive_card["actions"][0]["data"]["document_ref"])


def test_missing_fields_then_high_value_approval_then_filed(service: DocFlowService) -> None:
    first = service.classify_and_process(
        ClassifyDocumentRequest(
            filename="inv-big.pdf",
            subject="Equipment Invoice",
            source_message_id="msg-big-1",
            content_text=(
                "Invoice Number: INV-999\nVendor: Apex Gear\n"
                "Total USD: $15,000.00\nDue Date: 2027-01-20"
            ),
        )
    )
    assert first.status == "needs_info"
    assert first.missing_fields == ["cost_center"]
    assert first.adaptive_card is not None

    # Duplicate trigger returns same document idempotently
    dup = service.classify_and_process(
        ClassifyDocumentRequest(
            filename="inv-big.pdf",
            subject="Equipment Invoice",
            source_message_id="msg-big-1",
            content_text="different text ignored because source_message_id matches",
        )
    )
    assert dup.duplicate is True
    assert dup.document_id == first.document_id

    # Supplying missing cost_center triggers approval gate because amount >= $10k
    completed = service.complete_missing_fields(
        first.document_id,
        CompleteFieldsRequest(document_ref=_ref(first), fields={"cost_center": "CC-CAP-10"}),
    )
    assert completed.status == "awaiting_approval"
    assert completed.requires_approval is True

    # Approving files to SharePoint
    approved = service.approve_document(
        first.document_id,
        ApproveDocumentRequest(
            document_ref=_ref(completed),
            approved=True,
            approver_email="cfo@swanvik-group.example.com",
            comment="Looks good",
        ),
    )
    assert approved.status == "filed"
    assert approved.sharepoint_path is not None

    # Re-approving a filed document raises DocumentStateError
    with pytest.raises(DocumentStateError):
        service.approve_document(
            first.document_id,
            ApproveDocumentRequest(
                document_ref=_ref(completed),
                approved=False,
                approver_email="cfo@swanvik-group.example.com",
            ),
        )


def test_provider_failure_routes_safely_to_manual_review(
    session_factory: sessionmaker[Session],
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    class _BrokenProvider:
        name = "broken"
        model_name = "broken"

        def classify_and_extract(
            self, filename: str, subject: str, content_text: str
        ) -> ExtractionResult:
            del filename, subject, content_text
            raise ProviderError("503 upstream")

    svc = DocFlowService(session_factory, _BrokenProvider(), LocalSharePointClient(), settings)
    out = svc.classify_and_process(ClassifyDocumentRequest(filename="a.pdf", content_text="hello"))
    assert out.status == "manual_review"
    assert out.target_library == "Intake/ManualReview"
    # The failure alert in infra/main.tf searches the log for this text.
    lines = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    alert = Path("infra/main.tf").read_text(encoding="utf-8")
    assert '"message": "provider_failed"' in lines
    assert '"message": "provider_failed"' in alert


def test_each_step_logs_one_event_without_document_content(
    service: DocFlowService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="docflow")
    request = ClassifyDocumentRequest(
        filename="apex-gear-secret-deal.pdf",
        subject="Equipment Invoice",
        source_message_id="msg-log-1",
        content_text=(
            "Invoice Number: INV-1001\nVendor: Apex Gear\n"
            "Total USD: $15,000.00\nDue Date: 2027-01-20"
        ),
    )
    first = service.classify_and_process(request)
    service.classify_and_process(request)
    completed = service.complete_missing_fields(
        first.document_id,
        CompleteFieldsRequest(document_ref=_ref(first), fields={"cost_center": "CC-CAP-10"}),
    )
    service.approve_document(
        first.document_id,
        ApproveDocumentRequest(
            document_ref=_ref(completed),
            approved=True,
            approver_email="cfo@swanvik-group.example.com",
        ),
    )

    records = [r for r in caplog.records if r.name == "docflow"]
    fields = [r.__dict__["fields"] for r in records]
    steps = zip(records, fields, strict=True)
    assert [(r.getMessage(), f["status"], f["duplicate"]) for r, f in steps] == [
        ("document_classified", "needs_info", False),
        ("document_classified", "needs_info", True),
        ("document_fields_completed", "awaiting_approval", False),
        ("document_approval_decided", "filed", False),
    ]
    assert all(f["document_id"] == first.document_id for f in fields)
    logged = str(fields)
    for private in ("Apex", "apex-gear", "INV-1001", "cfo@"):
        assert private not in logged


def test_a_refused_step_logs_no_event(
    service: DocFlowService, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="docflow")
    with pytest.raises(KeyError):
        service.approve_document(
            999,
            ApproveDocumentRequest(
                document_ref="x", approved=True, approver_email="cfo@swanvik-group.example.com"
            ),
        )
    assert [r for r in caplog.records if r.name == "docflow"] == []
