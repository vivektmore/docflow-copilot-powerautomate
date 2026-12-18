"""Live HTTP smoke check against a running Swanvik Document Flow Agent instance."""

from __future__ import annotations

import os
import sys

import httpx


def _require(condition: bool, msg: str) -> None:
    if not condition:
        raise RuntimeError(msg)


def main() -> int:
    base_url = (
        sys.argv[1] if len(sys.argv) > 1 else os.environ.get("APP_URL", "http://127.0.0.1:8000")
    ).rstrip("/")
    api_key = os.environ.get("CONNECTOR_API_KEY", "dcf_local_development_key_not_secret")
    headers = {"X-API-Key": api_key}

    with httpx.Client(timeout=15.0) as client:
        r = client.get(f"{base_url}/health")
        r.raise_for_status()
        _require(r.json()["status"] == "ok", f"Unexpected health: {r.text}")

        r = client.post(
            f"{base_url}/api/v1/documents/classify",
            headers=headers,
            json={
                "filename": "smoke-inv.pdf",
                "subject": "Invoice INV-SMOKE-1",
                "content_text": (
                    "Invoice Number: INV-SMOKE-1\nVendor: Smoke Test Co\n"
                    "Total USD: $500.00\nDue Date: 2027-01-15\nCost Center: CC-OPS-1"
                ),
            },
        )
        r.raise_for_status()
        _require(r.json()["status"] == "filed", f"Expected filed status: {r.text}")

    print(f"Smoke check passed against {base_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
