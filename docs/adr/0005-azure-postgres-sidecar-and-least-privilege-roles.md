# ADR 0005: Scale-to-Zero Azure Container Apps with Postgres Sidecar

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Keeping infrastructure idle costs near zero while preserving least-privilege database access and reproducible deployments.

## Decision

Deploy `ca-docflow-copilot-powerautomate` on Azure Container Apps Consumption with `min_replicas = 0`, a `postgres:16-alpine` sidecar on `EmptyDir`, and least-privilege `docflow_app` DB role configured during `docflow bootstrap`.

## Consequences

- Idle spend stays near zero; migrating to Azure Database for PostgreSQL requires only changing DB URL secrets.
