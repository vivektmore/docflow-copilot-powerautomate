"""Deterministic SharePoint routing, required metadata validation, and Adaptive Card builders."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

CONFIDENCE_FLOOR = 0.80


@dataclass(frozen=True)
class DocumentPolicy:
    doc_type: str
    library: str
    required_fields: tuple[str, ...]
    amount_field: str | None = None
    approval_threshold_usd: Decimal | None = None


POLICIES: dict[str, DocumentPolicy] = {
    "invoice": DocumentPolicy(
        doc_type="invoice",
        library="Finance/Invoices",
        required_fields=(
            "vendor_name",
            "invoice_number",
            "total_amount_usd",
            "due_date",
            "cost_center",
        ),
        amount_field="total_amount_usd",
        approval_threshold_usd=Decimal("10000"),
    ),
    "contract": DocumentPolicy(
        doc_type="contract",
        library="Legal/Contracts",
        required_fields=(
            "counterparty",
            "effective_date",
            "renewal_date",
            "contract_value_usd",
            "owner_email",
        ),
        amount_field="contract_value_usd",
        approval_threshold_usd=Decimal("25000"),
    ),
    "purchase_order": DocumentPolicy(
        doc_type="purchase_order",
        library="Operations/PurchaseOrders",
        required_fields=("vendor_name", "po_number", "total_amount_usd", "cost_center"),
        amount_field="total_amount_usd",
        approval_threshold_usd=Decimal("15000"),
    ),
    "hr_onboarding": DocumentPolicy(
        doc_type="hr_onboarding",
        library="HR/Onboarding",
        required_fields=("employee_name", "department", "start_date"),
    ),
}

MANUAL_REVIEW_LIBRARY = "Intake/ManualReview"


@dataclass(frozen=True)
class RoutingDecision:
    status: str
    target_library: str
    missing_fields: list[str]
    requires_approval: bool


def evaluate_filing_policy(
    doc_type: str,
    confidence: float,
    metadata: dict[str, Any],
) -> RoutingDecision:
    """Deterministically compute target library, missing fields, and approval requirement."""
    policy = POLICIES.get(doc_type)
    if policy is None or confidence < CONFIDENCE_FLOOR:
        return RoutingDecision(
            status="manual_review",
            target_library=MANUAL_REVIEW_LIBRARY,
            missing_fields=[],
            requires_approval=False,
        )

    missing = [
        field
        for field in policy.required_fields
        if field not in metadata or metadata[field] in (None, "", [])
    ]
    if missing:
        return RoutingDecision(
            status="needs_info",
            target_library=policy.library,
            missing_fields=missing,
            requires_approval=False,
        )

    if policy.amount_field and policy.approval_threshold_usd is not None:
        amount = parse_amount(metadata.get(policy.amount_field))
        if amount is None:
            # Fail closed: an amount we cannot read must never skip the approval gate.
            return RoutingDecision(
                status="needs_info",
                target_library=policy.library,
                missing_fields=[policy.amount_field],
                requires_approval=False,
            )
        if amount >= policy.approval_threshold_usd:
            return RoutingDecision(
                status="awaiting_approval",
                target_library=policy.library,
                missing_fields=[],
                requires_approval=True,
            )

    return RoutingDecision(
        status="ready_to_file",
        target_library=policy.library,
        missing_fields=[],
        requires_approval=False,
    )


def build_missing_fields_card(
    document_id: int,
    document_ref: str,
    filename: str,
    doc_type: str,
    missing_fields: list[str],
) -> dict[str, Any]:
    """Build a Teams Adaptive Card requesting only the missing metadata fields."""
    inputs = [
        {
            "type": "Input.Text",
            "id": field,
            "label": field.replace("_", " ").title(),
            "placeholder": f"Enter {field.replace('_', ' ')}",
        }
        for field in missing_fields
    ]
    return {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.5",
        "body": [
            {
                "type": "TextBlock",
                "text": f"Missing metadata for {filename} (#{document_id})",
                "weight": "Bolder",
                "size": "Medium",
            },
            {
                "type": "TextBlock",
                "text": (
                    f"Classified as {doc_type}. Please provide the required SharePoint columns:"
                ),
                "wrap": True,
            },
            *inputs,
        ],
        "actions": [
            {
                "type": "Action.Submit",
                "title": "Submit Metadata & File",
                "data": {
                    "action": "complete_fields",
                    "document_id": document_id,
                    "document_ref": document_ref,
                },
            }
        ],
    }


def build_approval_card(
    document_id: int,
    document_ref: str,
    filename: str,
    doc_type: str,
    target_library: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Build a Teams Adaptive Card requesting manager approval for a high-value document."""
    facts = [{"title": k.replace("_", " ").title(), "value": str(v)} for k, v in metadata.items()]
    return {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": "1.5",
        "body": [
            {
                "type": "TextBlock",
                "text": f"Approval Required: {filename} (#{document_id})",
                "weight": "Bolder",
                "size": "Medium",
            },
            {
                "type": "TextBlock",
                "text": (
                    f"Classified as {doc_type} for {target_library}. "
                    "Value exceeds the automatic filing threshold."
                ),
                "wrap": True,
            },
            {"type": "FactSet", "facts": facts},
        ],
        "actions": [
            {
                "type": "Action.Submit",
                "title": "Approve & File",
                "style": "positive",
                "data": {
                    "action": "approve",
                    "approved": True,
                    "document_id": document_id,
                    "document_ref": document_ref,
                },
            },
            {
                "type": "Action.Submit",
                "title": "Reject",
                "style": "destructive",
                "data": {
                    "action": "approve",
                    "approved": False,
                    "document_id": document_id,
                    "document_ref": document_ref,
                },
            },
        ],
    }


_AMOUNT_RE = re.compile(r"^\$?\s*-?\d+(?:\.\d+)?$")


def parse_amount(value: Any) -> Decimal | None:
    """Parse a USD amount like ``$12,500.00`` exactly; return None if it can't be read."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        value = repr(value)
    if not isinstance(value, str):
        return None
    cleaned = value.replace(",", "").strip()
    if not _AMOUNT_RE.match(cleaned):
        return None
    try:
        amount = Decimal(cleaned.lstrip("$").strip())
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None
