# ADR 0002: SharePointClient Protocol with Microsoft Graph and Local Postgres Simulator

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Running tests and local development against a live Microsoft 365 tenant requires tenant admin consent and Graph API credentials.

## Decision

Introduce a `SharePointClient` protocol with `GraphSharePointClient` (Microsoft Graph v1.0) and `LocalSharePointClient` (persisting filed documents and metadata columns in Postgres `sharepoint_files`).

## Consequences

- `docker compose up` runs end-to-end with zero M365 credentials.
- Flipping `SHAREPOINT_BACKEND=graph` with app registration credentials targets a real SharePoint site without changing filing logic.
