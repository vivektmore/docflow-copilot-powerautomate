# Swanvik Document Flow Agent (`docflow-copilot-powerautomate`)

Hybrid Microsoft Copilot Studio, Power Automate, and Azure AI Foundry document-filing agent for **Swanvik Group**: classifies incoming Outlook/Teams documents, extracts SharePoint metadata, prompts for missing fields via Adaptive Cards, enforces approval gates on high-value filings, and files approved records into SharePoint libraries.

## What It Does
- **Scrubbed Power Platform Artifacts:** Includes OpenAPI 2.0 custom connector (`swagger.json`), Copilot Studio Teams topic YAML, Adaptive Card template, and Outlook intake Power Automate flow, guarded by `scripts/scrub_solution.py --check` in pre-commit and CI.
- **Deterministic Filing & Approval Rules:** Enforces required SharePoint columns per document class (`Finance/Invoices`, `Legal/Contracts`, `Procurement/PurchaseOrders`, `HR/Onboarding`) and requires human approval on `>= $10,000` documents regardless of document text.
- **Zero-Key Local Workbench + Graph Swap-In:** Runs locally against a Postgres SharePoint simulator (`SHAREPOINT_BACKEND=local`) with a Teams/SharePoint Workbench UI at `/`, and switches to Microsoft Graph (`SHAREPOINT_BACKEND=graph`) and Azure AI Foundry (`PROVIDER=azure_foundry`) via env vars.

## Architecture
```mermaid
flowchart LR
  M365[Outlook / Copilot Studio Teams] --> CONN[Custom Connector OpenAPI]
  CONN --> API[FastAPI DocFlow API]
  API --> LLM[Azure AI Foundry / Ollama / Fake]
  API --> RULES[Deterministic Filing & Approval Rules]
  RULES --> SP[SharePoint Graph / Local Postgres]
```
Outlook attachments and Teams uploads call the FastAPI service via the custom connector. Classification and extraction run through Azure AI Foundry (or local Fake/Ollama), deterministic Python rules gate missing fields and high-value approvals, and approved records file into SharePoint.

## Quick Start
```bash
cp .env.example .env
docker compose up -d --build
uv run python scripts/smoke.py
```

## Failure Modes
| Failure / Edge Case | Handling |
|---|---|
| Missing required SharePoint metadata | Returns `needs_fields` with a Teams Adaptive Card payload |
| Document value >= $10,000 | Enforces `pending_approval` regardless of prompt injection in document text |
| Unclassifiable or corrupted scan | Routes to `needs_review` without filing into SharePoint |
| Duplicate `source_message_id` | Returns existing filing outcome idempotently |
| Tenant GUID / personal email in `powerplatform/` | Blocked automatically by `scripts/scrub_solution.py --check` in CI |

## Numbers (Measured 2026-12-18, Offline Suite)
| Metric | Result |
|---|---|
| Unit & integration tests | 9 passed |
| Branch coverage | 82.41% (gate >= 80%) |
| Document classification & routing evals | 20 / 20 passed (100.0%) |
| Avg offline latency | 13.2 ms |
| Power Platform scrub violations | 0 |

## Tech Stack
Microsoft Copilot Studio, Power Automate, OpenAPI 2.0 Custom Connector, Python 3.12, `uv`, FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL 16, Azure AI Foundry, Microsoft Graph, Docker, Terraform, GitHub Actions.

## Project Structure
- `powerplatform/` — scrubbed Custom Connector, Copilot Studio topic & Adaptive Card, Power Automate Outlook flow
- `src/docflow/` — FastAPI API, filing rules, Foundry/Ollama/Fake providers, SharePoint Graph/Local clients, workbench UI
- `scripts/scrub_solution.py` — automated tenant/email leakage validator
- `evals/` — 20-document benchmark (`dataset.json`) and measured results (`latest_results.json`)
- `docs/specs/`, `docs/plans/`, `docs/adr/` — accepted design spec, implementation plan, and 5 ADRs
- `infra/` — Azure Container Apps Terraform with Postgres 16 sidecar

## ADRs & Design Docs
- Design Spec: `docs/specs/2026-12-16-docflow-copilot-powerautomate-design.md`
- Implementation Plan: `docs/plans/2026-12-16-docflow-copilot-powerautomate-plan.md`
- `docs/adr/0001-hybrid-copilot-studio-and-foundry-code.md`
- `docs/adr/0002-local-sharepoint-simulator-behind-protocol.md`
- `docs/adr/0003-deterministic-approval-and-routing-rules.md`
- `docs/adr/0004-powerplatform-solution-scrubbing-in-ci.md`
- `docs/adr/0005-azure-postgres-sidecar-and-least-privilege-roles.md`

## Deploy to Azure
Provision the Azure Container App (with Postgres 16 sidecar and `min_replicas = 0`) from `infra/` via `terraform init && terraform apply` (set `budget_contact_emails` and `monthly_budget_amount`, in your subscription's billing currency, in a git-ignored `terraform.tfvars`; alerts go out at 50% and 100% of it), then push a semantic version tag (`git tag v1.0.0 && git push origin v1.0.0`) to trigger `.github/workflows/deploy.yml` (GHCR push, Azure OIDC update, and `/health` + smoke verification). Tear down all cloud resources cleanly at any time with `terraform destroy` inside `infra/`.

## Possible Next Steps
- Import the scrubbed Power Platform artifacts into a Microsoft 365 Developer tenant and wire live Graph SharePoint filing.
- Add Azure Document Intelligence OCR pre-processing for scanned PDFs.

## Production & Engineering Standards
- **Privacy-Safe Structured Logging:** A shared redaction filter ([`log_setup.py`](src/docflow/log_setup.py)) scrubs URL query strings, `Authorization` headers, API keys, emails, and phone numbers before log emission, verified by unit tests ([`test_logging.py`](tests/unit/test_logging.py)).
- **Automated Tenant & Solution Scrubbing:** [`scripts/scrub_solution.py`](scripts/scrub_solution.py) runs in pre-commit and CI to block tenant GUIDs, environment URLs, and personal emails across all exported [`powerplatform/`](powerplatform/) artifacts.
- **Deterministic Filing & Approval Guardrails:** Required SharePoint metadata checks, `>= $10,000` human approval thresholds, and idempotent `source_message_id` handling live in Python ([`filing_rules.py`](src/docflow/filing_rules.py)) so prompt injection inside documents cannot bypass compliance gates.
- **Automated Quality Gates & Offline Evals:** Every pull request runs `ruff`, `mypy --strict`, `pytest` (`>= 80%` branch coverage gate), real PostgreSQL tests, a 20-document classification/routing benchmark ([`evals/dataset.json`](evals/dataset.json)), `gitleaks`, `pip-audit`, a banned-word check, Docker build + Trivy image scan, and Terraform validation ([`ci.yml`](.github/workflows/ci.yml)).
- **Least-Privilege Data & Zero-Secret Azure Delivery:** Database migrations ([`migrations/`](migrations/)) enforce a least-privilege application role, `compose.yaml` binds ports strictly to `127.0.0.1`, and [`deploy.yml`](.github/workflows/deploy.yml) gates releases on CI using SHA-pinned actions and passwordless Azure OIDC against [`infra/`](infra/) Terraform.

## Adapting This for Your Team
This codebase is built for rapid enterprise customization: import the scrubbed Copilot Studio topic, Adaptive Card, Custom Connector, and Power Automate flow into your Microsoft 365 tenant, switch `SHAREPOINT_BACKEND=graph` and `PROVIDER=azure_foundry` via environment variables, map your SharePoint libraries and approval thresholds in `filing_rules.py`, and deploy into your Azure subscription with `infra/`.

---
*All company names, documents, SharePoint libraries, and contacts belong to fictional Swanvik Group and use synthetic data.*

**Hire me:** [LinkedIn](https://www.linkedin.com/in/vivektmore/) · vivektmore@gmail.com
