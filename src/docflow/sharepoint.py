"""SharePointClient protocol with Microsoft Graph and local Postgres simulator backends."""

from __future__ import annotations

import json
from typing import Any, Protocol

import httpx
from sqlalchemy.orm import Session

from docflow.config import Settings
from docflow.errors import SharePointError
from docflow.models import SharePointFile


class SharePointClient(Protocol):
    name: str

    def file_document(
        self,
        session: Session,
        document_id: int,
        library_name: str,
        filename: str,
        content_text: str,
        metadata: dict[str, Any],
    ) -> str:
        """Upload a document with metadata columns and return the SharePoint path."""
        ...


class LocalSharePointClient:
    """Postgres-backed SharePoint library simulator for zero-key local runs and CI."""

    name = "local"

    def file_document(
        self,
        session: Session,
        document_id: int,
        library_name: str,
        filename: str,
        content_text: str,
        metadata: dict[str, Any],
    ) -> str:
        del content_text
        safe_name = filename.replace("/", "_").replace("\\", "_")
        path = f"/{library_name}/{document_id}_{safe_name}"
        session.add(
            SharePointFile(
                document_id=document_id,
                library_name=library_name,
                file_path=path,
                columns_json=json.dumps(metadata, sort_keys=True),
            )
        )
        session.flush()
        return path


class GraphSharePointClient:
    """Microsoft Graph API v1.0 client for filing into a real SharePoint document library."""

    name = "graph"

    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        site_id: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not all([tenant_id, client_id, client_secret, site_id]):
            raise SharePointError(
                "M365_TENANT_ID, M365_CLIENT_ID, M365_CLIENT_SECRET, and SHAREPOINT_SITE_ID "
                "are required for graph backend."
            )
        self._tenant_id = tenant_id
        self._client_id = client_id
        self._client_secret = client_secret
        self._site_id = site_id
        self._http = http_client or httpx.Client(timeout=20.0)

    def file_document(
        self,
        session: Session,
        document_id: int,
        library_name: str,
        filename: str,
        content_text: str,
        metadata: dict[str, Any],
    ) -> str:
        token = self._acquire_token()
        headers = {"Authorization": f"Bearer {token}"}
        safe_name = filename.replace("/", "_")
        upload_url = (
            f"https://graph.microsoft.com/v1.0/sites/{self._site_id}/drive/root:"
            f"/{library_name}/{document_id}_{safe_name}:/content"
        )
        try:
            up = self._http.put(upload_url, headers=headers, content=content_text.encode("utf-8"))
            up.raise_for_status()
            item = up.json()
            item_id = str(item["id"])
            fields_url = (
                f"https://graph.microsoft.com/v1.0/sites/{self._site_id}/drive/items/"
                f"{item_id}/listItem/fields"
            )
            patch = self._http.patch(fields_url, headers=headers, json=metadata)
            patch.raise_for_status()
        except (httpx.HTTPError, KeyError) as exc:
            raise SharePointError(f"Microsoft Graph SharePoint filing failed: {exc}") from exc

        path = f"/{library_name}/{document_id}_{safe_name}"
        session.add(
            SharePointFile(
                document_id=document_id,
                library_name=library_name,
                file_path=path,
                columns_json=json.dumps(metadata, sort_keys=True),
            )
        )
        session.flush()
        return path

    def _acquire_token(self) -> str:
        url = f"https://login.microsoftonline.com/{self._tenant_id}/oauth2/v2.0/token"
        try:
            resp = self._http.post(
                url,
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
            )
            resp.raise_for_status()
            return str(resp.json()["access_token"])
        except (httpx.HTTPError, KeyError) as exc:
            raise SharePointError(f"Failed to acquire Graph API token: {exc}") from exc


def build_sharepoint_client(settings: Settings) -> SharePointClient:
    if settings.sharepoint_backend == "graph":
        return GraphSharePointClient(
            tenant_id=settings.m365_tenant_id,
            client_id=settings.m365_client_id,
            client_secret=settings.m365_client_secret.get_secret_value(),
            site_id=settings.sharepoint_site_id,
        )
    return LocalSharePointClient()
