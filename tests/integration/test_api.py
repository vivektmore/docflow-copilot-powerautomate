"""API integration tests for health, connector endpoints, and SharePoint listing."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient


def _ref(outcome: dict[str, Any]) -> str:
    return str(outcome["adaptive_card"]["actions"][0]["data"]["document_ref"])


def test_health_ui_and_full_connector_lifecycle(api_client: TestClient) -> None:
    assert api_client.get("/health").status_code == 200
    assert "Swanvik Document Flow Agent" in api_client.get("/").text

    # Missing API key rejected
    assert (
        api_client.post(
            "/api/v1/documents/classify",
            json={"filename": "a.pdf", "content_text": "hello"},
        ).status_code
        == 401
    )

    headers = {"X-API-Key": "test-connector-key"}
    res = api_client.post(
        "/api/v1/documents/classify",
        headers=headers,
        json={
            "filename": "inv-api.pdf",
            "subject": "Invoice",
            "content_text": (
                "Invoice Number: INV-777\nVendor: Northstar\n"
                "Total USD: $12,000.00\nDue Date: 2027-01-20"
            ),
        },
    )
    assert res.status_code == 200
    doc_id = res.json()["document_id"]
    assert res.json()["status"] == "needs_info"
    listed = api_client.get("/api/v1/documents", headers=headers).json()["documents"][0]
    assert listed["adaptive_card"] == res.json()["adaptive_card"]

    c = api_client.post(
        f"/api/v1/documents/{doc_id}/complete",
        headers=headers,
        json={"document_ref": _ref(res.json()), "fields": {"cost_center": "CC-FIN-99"}},
    )
    assert c.status_code == 200
    assert c.json()["status"] == "awaiting_approval"

    # The earlier card, or one from before a database reset, must not approve this document.
    for old_ref in (_ref(res.json()), "0" * 64):
        stale = api_client.post(
            f"/api/v1/documents/{doc_id}/approve",
            headers=headers,
            json={"document_ref": old_ref, "approved": True, "approver_email": "a@example.com"},
        )
        assert stale.status_code == 409

    a = api_client.post(
        f"/api/v1/documents/{doc_id}/approve",
        headers=headers,
        json={
            "document_ref": _ref(c.json()),
            "approved": True,
            "approver_email": "lead@swanvik-group.example.com",
        },
    )
    assert a.status_code == 200
    assert a.json()["status"] == "filed"

    docs = api_client.get("/api/v1/documents", headers=headers)
    assert len(docs.json()["documents"]) == 1
    assert docs.json()["documents"][0]["adaptive_card"] is None

    sp = api_client.get("/api/v1/sharepoint/libraries", headers=headers)
    assert len(sp.json()["files"]) == 1
