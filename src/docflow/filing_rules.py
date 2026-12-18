"""Deterministic SharePoint routing, required metadata validation, and Adaptive Card builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

CONFIDENCE_FLOOR = 0.80


@dataclass(frozen=True)
class DocumentPolicy:
    doc_type: str
    library: str
    required_fields: tuple[str, ...]
    amount_field: str | None = None
    approval_threshold_usd: float | None = None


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
        approval_threshold_usd=10_000.0,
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
        approval_threshold_usd=25_000.0,
    ),
    "purchase_order": DocumentPolicy(
        doc_type="purchase_order",
        library="Operations/PurchaseOrders",
        required_fields=("vendor_name", "po_number", "total_amount_usd", "cost_center"),
        amount_field="total_amount_usd",
        approval_threshold_usd=15_000.0,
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
        raw_amount = metadata.get(policy.amount_field)
        amount = _parse_float(raw_amount)
        if amount is not None and amount >= policy.approval_threshold_usd:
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
                "data": {"action": "complete_fields", "document_id": document_id},
            }
        ],
    }


def build_approval_card(
    document_id: int,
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
                "data": {"action": "approve", "approved": True, "document_id": document_id},
            },
            {
                "type": "Action.Submit",
                "title": "Reject",
                "style": "destructive",
                "data": {"action": "approve", "approved": False, "document_id": document_id},
            },
        ],
    }


def _parse_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace("$", "").replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None
