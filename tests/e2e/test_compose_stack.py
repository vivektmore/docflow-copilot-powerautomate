"""End-to-end test against a running docker compose stack."""

from __future__ import annotations

import os

import httpx
import pytest


@pytest.mark.e2e
def test_compose_stack_end_to_end() -> None:
    base_url = os.environ.get("APP_URL", "http://127.0.0.1:8000").rstrip("/")
    api_key = os.environ.get("CONNECTOR_API_KEY", "dcf_local_development_key_not_secret")
    headers = {"X-API-Key": api_key}

    with httpx.Client(timeout=15.0) as client:
        assert client.get(f"{base_url}/health").status_code == 200
        res = client.post(
            f"{base_url}/api/v1/documents/classify",
            headers=headers,
            json={
                "filename": "e2e-po.pdf",
                "subject": "Purchase Order PO-E2E",
                "content_text": (
                    "Purchase Order\nPO Number: PO-E2E\nVendor: E2E Co\n"
                    "Total USD: $1,100.00\nCost Center: CC-OPS-1"
                ),
            },
        )
        assert res.status_code == 200
        assert res.json()["status"] == "filed"
