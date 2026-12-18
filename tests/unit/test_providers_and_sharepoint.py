"""Unit tests for AzureFoundryProvider, OllamaFoundryProvider, and GraphSharePointClient."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from docflow.config import Settings
from docflow.errors import ProviderError, SharePointError
from docflow.models import DocumentRecord
from docflow.providers import (
    AzureFoundryProvider,
    OllamaFoundryProvider,
    build_provider,
)
from docflow.sharepoint import GraphSharePointClient, build_sharepoint_client


def test_providers_require_config_and_parse_json() -> None:
    with pytest.raises(ProviderError):
        AzureFoundryProvider(endpoint="", api_key="", deployment="gpt-4o-mini")

    def handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "doc_type": "invoice",
                                    "confidence": 0.96,
                                    "metadata": {"vendor_name": "Acme"},
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    az = AzureFoundryProvider("https://example.openai.azure.com", "k", "gpt-4o-mini", client=client)
    res = az.classify_and_extract("a.pdf", "subj", "body")
    assert res.doc_type == "invoice"
    assert res.confidence == 0.96

    ol = OllamaFoundryProvider("http://127.0.0.1:11434", "llama3.2", client=client)
    assert ol.classify_and_extract("a.pdf", "subj", "body").doc_type == "invoice"
    assert build_provider(Settings(provider="fake")).name == "fake"


def test_graph_sharepoint_client(session_factory: sessionmaker[Session]) -> None:
    with pytest.raises(SharePointError):
        GraphSharePointClient("", "", "", "")

    def handler(request: httpx.Request) -> httpx.Response:
        if "oauth2/v2.0/token" in str(request.url):
            return httpx.Response(200, json={"access_token": "tok123"})
        if request.method == "PUT":
            return httpx.Response(201, json={"id": "sp-item-1"})
        return httpx.Response(200, json={"updated": True})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    sp = GraphSharePointClient("tid", "cid", "sec", "site1", http_client=http)
    with session_factory() as session:
        doc = DocumentRecord(
            content_hash="abc",
            filename="inv.pdf",
            content_text="body",
            target_library="Finance/Invoices",
            status="ready_to_file",
        )
        session.add(doc)
        session.flush()
        path = sp.file_document(session, doc.id, "Finance/Invoices", "inv.pdf", "body", {"a": 1})
        assert path.startswith("/Finance/Invoices/")

    assert build_sharepoint_client(Settings(sharepoint_backend="local")).name == "local"
