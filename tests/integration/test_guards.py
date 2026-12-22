"""Kill switch and rate limit on the connector API."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from docflow.api import create_app
from docflow.config import Settings
from docflow.db import build_engine
from docflow.guards import RateLimiter, client_key
from docflow.models import Base
from docflow.providers import FakeFoundryProvider
from docflow.sharepoint import LocalSharePointClient

HEADERS = {"X-API-Key": "test-connector-key"}
DOC = {"filename": "inv.pdf", "subject": "Invoice", "content_text": "Invoice Number: INV-1"}


def _client(tmp_path: Path, settings: Settings, **updates: object) -> TestClient:
    db = f"sqlite:///{tmp_path / 'guards.db'}"
    cfg = settings.model_copy(update={"database_url_admin": db, "database_url_app": db, **updates})
    engine = build_engine(db)
    Base.metadata.create_all(engine)
    engine.dispose()
    app = create_app(
        settings=cfg, provider=FakeFoundryProvider(), sharepoint=LocalSharePointClient()
    )
    return TestClient(app)


def test_kill_switch_stops_classification_and_shows_in_health(
    tmp_path: Path, settings: Settings
) -> None:
    with _client(tmp_path, settings, automation_paused=True) as client:
        assert client.get("/health").json()["automation"] == "paused"
        res = client.post("/api/v1/documents/classify", headers=HEADERS, json=DOC)
        assert res.status_code == 503
        assert client.get("/api/v1/documents", headers=HEADERS).json()["documents"] == []


def test_rate_limit_returns_429_with_retry_after(tmp_path: Path, settings: Settings) -> None:
    with _client(tmp_path, settings, rate_limit_per_minute=2) as client:
        for _ in range(2):
            assert client.get("/api/v1/documents", headers=HEADERS).status_code == 200
        blocked = client.get("/api/v1/documents", headers=HEADERS)
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
        # Health stays reachable for the platform probe.
        assert client.get("/health").status_code == 200


def test_rate_limiter_window_resets() -> None:
    limiter = RateLimiter(1)
    assert limiter.allow("a", 0.0)
    assert not limiter.allow("a", 1.0)
    assert limiter.allow("b", 1.0)
    assert limiter.allow("a", 61.0)


def test_client_key_trusts_only_configured_proxy_hops() -> None:
    from starlette.requests import Request

    scope = {
        "type": "http",
        "client": ("10.0.0.1", 1234),
        "headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.9")],
    }
    request = Request(scope)
    assert client_key(request, 0) == "10.0.0.1"
    assert client_key(request, 1) == "203.0.113.9"
    assert client_key(request, 3) == "10.0.0.1"
