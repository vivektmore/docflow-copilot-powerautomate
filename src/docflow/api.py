"""FastAPI HTTP API backing the Power Platform Custom Connector and Teams Simulator UI."""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select

from docflow.config import STATIC_DIR, Settings
from docflow.db import build_engine, build_session_factory, check_database_health, session_scope
from docflow.errors import DocumentStateError, UnauthorizedError
from docflow.guards import RateLimiter, client_key
from docflow.models import (
    ApproveDocumentRequest,
    ClassifyDocumentRequest,
    CompleteFieldsRequest,
    DocumentRecord,
    FilingOutcome,
    SharePointFile,
)
from docflow.providers import FoundryProvider, build_provider
from docflow.service import (
    DocFlowService,
    configure_logging,
    open_card,
    verify_connector_api_key,
)
from docflow.sharepoint import SharePointClient, build_sharepoint_client


def create_app(
    settings: Settings | None = None,
    provider: FoundryProvider | None = None,
    sharepoint: SharePointClient | None = None,
    limiter: RateLimiter | None = None,
) -> FastAPI:
    cfg = settings or Settings()
    configure_logging(cfg.log_level)

    engine = build_engine(cfg.effective_app_database_url)
    sessions = build_session_factory(engine)
    active_provider = provider or build_provider(cfg)
    active_sp = sharepoint or build_sharepoint_client(cfg)
    service = DocFlowService(sessions, active_provider, active_sp, cfg)

    app = FastAPI(title="Swanvik Document Flow Agent", version="1.0.1")
    app.state.engine = engine
    app.state.service = service
    active_limiter = limiter or RateLimiter(cfg.rate_limit_per_minute)

    @app.middleware("http")
    async def rate_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path.startswith("/api/"):
            key = client_key(request, cfg.trusted_proxy_hops)
            now = time.monotonic()
            if not active_limiter.allow(key, now):
                return JSONResponse(
                    {"detail": "Rate limit exceeded"},
                    status_code=429,
                    headers={"Retry-After": str(active_limiter.retry_after(key, now))},
                )
        return await call_next(request)

    def _require_key(x_api_key: str | None) -> None:
        try:
            verify_connector_api_key(x_api_key, cfg.connector_api_key.get_secret_value())
        except UnauthorizedError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))

    @app.get("/health")
    def health() -> dict[str, Any]:
        if not check_database_health(engine):
            raise HTTPException(status_code=503, detail="Database health check failed")
        return {
            "status": "ok",
            "provider": active_provider.name,
            "sharepoint_backend": active_sp.name,
            "automation": "paused" if cfg.automation_paused else "on",
        }

    @app.post("/api/v1/documents/classify", response_model=FilingOutcome)
    def classify_document(
        req: ClassifyDocumentRequest,
        x_api_key: str | None = Header(default=None),
    ) -> FilingOutcome:
        _require_key(x_api_key)
        if cfg.automation_paused:
            # Kill switch: nothing is classified or filed; the sender keeps the document.
            raise HTTPException(
                status_code=503, detail="Automatic filing is paused; please file it by hand"
            )
        return service.classify_and_process(req)

    @app.post("/api/v1/documents/{document_id}/complete", response_model=FilingOutcome)
    def complete_document(
        document_id: int,
        req: CompleteFieldsRequest,
        x_api_key: str | None = Header(default=None),
    ) -> FilingOutcome:
        _require_key(x_api_key)
        try:
            return service.complete_missing_fields(document_id, req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DocumentStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/v1/documents/{document_id}/approve", response_model=FilingOutcome)
    def approve_document(
        document_id: int,
        req: ApproveDocumentRequest,
        x_api_key: str | None = Header(default=None),
    ) -> FilingOutcome:
        _require_key(x_api_key)
        try:
            return service.approve_document(document_id, req)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DocumentStateError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/v1/documents")
    def list_documents(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        _require_key(x_api_key)
        with session_scope(sessions) as session:
            docs = list(session.scalars(select(DocumentRecord).order_by(DocumentRecord.id.desc())))
            return {
                "documents": [
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "doc_type": d.doc_type,
                        "confidence": d.confidence,
                        "status": d.status,
                        "target_library": d.target_library,
                        "sharepoint_path": d.sharepoint_path,
                        "metadata": json.loads(d.metadata_json),
                        "missing_fields": json.loads(d.missing_fields_json),
                        "adaptive_card": open_card(d),
                    }
                    for d in docs
                ]
            }

    @app.get("/api/v1/sharepoint/libraries")
    def list_sharepoint_files(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        _require_key(x_api_key)
        with session_scope(sessions) as session:
            files = list(
                session.scalars(select(SharePointFile).order_by(SharePointFile.filed_at.desc()))
            )
            return {
                "files": [
                    {
                        "id": f.id,
                        "document_id": f.document_id,
                        "library_name": f.library_name,
                        "file_path": f.file_path,
                        "columns": json.loads(f.columns_json),
                        "filed_at": f.filed_at.isoformat(),
                    }
                    for f in files
                ]
            }

    return app
