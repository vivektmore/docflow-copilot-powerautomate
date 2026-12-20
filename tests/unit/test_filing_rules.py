"""Unit tests for deterministic routing, missing-field checks, and Adaptive Cards."""

from __future__ import annotations

from docflow.filing_rules import (
    build_approval_card,
    build_missing_fields_card,
    evaluate_filing_policy,
)


def test_low_confidence_or_unknown_goes_to_manual_review() -> None:
    d1 = evaluate_filing_policy("invoice", 0.55, {})
    assert d1.status == "manual_review"
    assert d1.target_library == "Intake/ManualReview"

    d2 = evaluate_filing_policy("unknown", 0.99, {})
    assert d2.status == "manual_review"


def test_missing_fields_and_approval_thresholds() -> None:
    d_missing = evaluate_filing_policy(
        "invoice",
        0.95,
        {"vendor_name": "Acme", "invoice_number": "INV-1", "total_amount_usd": 500},
    )
    assert d_missing.status == "needs_info"
    assert "cost_center" in d_missing.missing_fields
    card = build_missing_fields_card(1, "ref", "inv.pdf", "invoice", d_missing.missing_fields)
    assert card["type"] == "AdaptiveCard"

    d_approve = evaluate_filing_policy(
        "invoice",
        0.95,
        {
            "vendor_name": "Acme",
            "invoice_number": "INV-2",
            "total_amount_usd": "$12,500.00",
            "due_date": "2027-01-10",
            "cost_center": "CC-1",
        },
    )
    assert d_approve.status == "awaiting_approval"
    assert d_approve.requires_approval is True
    acard = build_approval_card(
        2, "ref", "inv.pdf", "invoice", d_approve.target_library, {"vendor_name": "Acme"}
    )
    assert len(acard["actions"]) == 2


INVOICE_BASE = {
    "vendor_name": "Acme",
    "invoice_number": "INV-9",
    "due_date": "2027-01-10",
    "cost_center": "CC-1",
}


def test_unreadable_amount_asks_for_it_instead_of_filing() -> None:
    for raw in ("USD 18,200", "eighteen thousand", "nan", "inf", "1e400", "-", True):
        decision = evaluate_filing_policy(
            "invoice", 0.95, {**INVOICE_BASE, "total_amount_usd": raw}
        )
        assert decision.status == "needs_info", raw
        assert decision.missing_fields == ["total_amount_usd"], raw
        assert decision.requires_approval is False


def test_amount_at_threshold_needs_approval_with_exact_decimal_math() -> None:
    for raw in ("$10,000.00", "10000", 10_000, " 10,000.001 "):
        decision = evaluate_filing_policy(
            "invoice", 0.95, {**INVOICE_BASE, "total_amount_usd": raw}
        )
        assert decision.status == "awaiting_approval", raw

    below = evaluate_filing_policy("invoice", 0.95, {**INVOICE_BASE, "total_amount_usd": "9999.99"})
    assert below.status == "ready_to_file"
