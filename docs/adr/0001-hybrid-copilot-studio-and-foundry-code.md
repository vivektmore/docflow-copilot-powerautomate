# ADR 0001: Keep Orchestration in Copilot Studio / Power Automate and Reasoning in Azure Code

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Low-code tools excel at M365 triggers (Outlook, Teams, SharePoint connectors) and user-facing Adaptive Cards, but encoding complex metadata validation, threshold rules, and regression evaluations inside visual flow branches becomes brittle and untestable.

## Decision

Keep Outlook triggers and Teams interaction in Power Automate / Copilot Studio, and route all classification, metadata validation, approval gating, and evaluation logic through a versioned Python FastAPI service backed by Azure AI Foundry.

## Consequences

- Business rules and prompts are tested in pytest and evaluated on a fixed 20-document dataset on every commit.
- Copilot Studio calls the backend through a single Custom Connector (`swagger.json`).
