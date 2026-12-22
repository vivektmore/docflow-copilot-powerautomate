# Swanvik Document Flow Agent (`docflow-copilot-powerautomate`)

[![CI](https://github.com/vivektmore/docflow-copilot-powerautomate/actions/workflows/ci.yml/badge.svg)](https://github.com/vivektmore/docflow-copilot-powerautomate/actions/workflows/ci.yml) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

Hybrid Microsoft Copilot Studio, Power Automate, and Azure AI Foundry document-filing agent for **Swanvik Group**: classifies incoming Outlook/Teams documents, extracts SharePoint metadata, prompts for missing fields via Adaptive Cards, enforces approval gates on high-value filings, and files approved records into SharePoint libraries.

[![An invoice is missing its cost center, gets it, is approved and filed; then an invoice that asks to skip approval is rejected](docs/media/ask-approve-file.gif)](https://youtu.be/NynZ4lCSbzs)

Recorded on a laptop with the built-in Teams and SharePoint simulator and the offline rules. The Copilot Studio topic, the Power Automate flow and the SharePoint connection haven't been run in a live Microsoft 365 tenant yet.

▶ **[Watch the 2-minute walkthrough](https://youtu.be/NynZ4lCSbzs)**: a filed invoice, a missing detail and an approval, then how it works, the test results and how to run it.

## What It Does
- **Scrubbed Power Platform Artifacts:** Includes OpenAPI 2.0 custom connector (`swagger.json`), Copilot Studio Teams topic YAML, Adaptive Card template, and Outlook intake Power Automate flow, guarded by `scripts/scrub_solution.py --check` in pre-commit and CI.
- **Deterministic Filing & Approval Rules:** Enforces required SharePoint columns per document class (`Finance/Invoices`, `Legal/Contracts`, `Operations/PurchaseOrders`, `HR/Onboarding`) and requires human approval from $10,000 for invoices, $15,000 for purchase orders and $25,000 for contracts, whatever the document says.
- **Zero-Key Local Workbench + Graph Swap-In:** Runs locally against a Postgres SharePoint simulator (`SHAREPOINT_BACKEND=local`) with a Teams/SharePoint Workbench UI at `/`, and switches to Microsoft Graph (`SHAREPOINT_BACKEND=graph`) and Azure AI Foundry (`PROVIDER=azure_foundry`) via env vars.

## Production Readiness

| Quality | What's in place | Where to look |
|---|---|---|
| **Security** | Approval limits and required fields are code, so text in a document can't skip them; exported Power Platform files are scrubbed of tenant details; CI scans for secrets, known vulnerabilities and code issues (CodeQL) and lists every dependency (SBOM); a [security policy](SECURITY.md) explains how to report a problem | [`filing_rules.py`](src/docflow/filing_rules.py), [`scrub_solution.py`](scripts/scrub_solution.py), [`ci.yml`](.github/workflows/ci.yml) |
| **Resilience** | If the model fails, the document goes to a person; repeated messages file once; an out-of-date card changes nothing; each client is rate-limited | [Failure modes](#failure-modes), [`test_service.py`](tests/unit/test_service.py) |
| **Observability** | A JSON log line for every step with latency and cost, without document content; an audit row beside it | [`service.py`](src/docflow/service.py), [`log_setup.py`](src/docflow/log_setup.py) |
| **Scalability** | Scales to zero when idle and up to **one replica**, by design: the database runs beside the app and is temporary. Growing past it needs a managed Postgres | [ADR 0005](docs/adr/0005-azure-postgres-sidecar-and-least-privilege-roles.md) |
| **Maintainability** | Strict types, 85% branch coverage, 20 labelled documents scored on every pull request, and a record of each major decision | [Numbers](#numbers-measured-2026-12-20-offline-suite), [Decisions](#adrs--design-docs) |
| **Operational ownership** | A kill switch pauses the automation without a redeploy; a guide for health checks, logs, common faults, rollback and key changes; releases wait for CI; failure and budget alerts | [Operating the service](docs/operations.md), [`deploy.yml`](.github/workflows/deploy.yml) |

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
cp .env.example .env   # then update .env for your own configuration
docker compose up -d --build --wait app
uv run python scripts/smoke.py
```
Open <http://127.0.0.1:8000> for the workbench. It runs on offline rules, with no keys.

## Failure Modes
| Failure / Edge Case | Handling |
|---|---|
| Missing required SharePoint metadata | Returns `needs_info` with a Teams Adaptive Card that asks for the missing fields |
| Amount at or above the limit for its type | Waits in `awaiting_approval`, even if the document says to skip approval |
| Card from before a database reset, or from before its details changed | Refused, because the button carries a reference to exactly what the card showed |
| Two people decide at once | A row lock lets the first decision through; the second is refused |
| Amount that can't be read | Asked for again; it never skips the approval check |
| Unclassifiable or corrupted scan | Routes to `manual_review` without filing into SharePoint |
| Same message or same text sent twice | Returns the existing document instead of filing it again; each attachment of an email has its own ID |
| Tenant GUID / personal email in `powerplatform/` | Blocked automatically by `scripts/scrub_solution.py --check` in CI |

## Numbers (Measured 2026-12-20, Offline Suite)
| Metric | Result |
|---|---|
| Unit & integration tests | 26 passed, plus 1 on real PostgreSQL (2026-12-22) |
| Branch coverage | 85% (gate >= 80%) |
| Document classification & routing evals | 20 / 20 passed (100.0%) |
| Avg offline latency | 11.7 ms |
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

## Deploy to Azure (Optional)
Provision the Azure Container App (with Postgres 16 sidecar and `min_replicas = 0`) from `infra/` via `terraform init && terraform apply` (set `budget_contact_emails` and `monthly_budget_amount`, in your subscription's billing currency, in a git-ignored `terraform.tfvars`; alerts go out at 50% and 100% of it), add the Azure sign-in secrets to the `production` environment and set the repository variable `AZURE_DEPLOY` to `true`. A version tag then runs CI, publishes the image to GHCR and updates the app ([`deploy.yml`](.github/workflows/deploy.yml)); without that variable, it only publishes the image. Tear down all cloud resources cleanly at any time with `terraform destroy` inside `infra/`.

## Possible Next Steps
- Import the Power Platform files into a Microsoft 365 tenant, send the card answers in Teams back to the `complete` and `approve` operations of the connector (the flow only posts the cards today), and file through Microsoft Graph.
- Add Azure Document Intelligence OCR pre-processing for scanned PDFs.
- **Data retention:** document text, extracted fields and approver emails stay in Postgres until deleted. Before real use, agree a retention period with the client (for example 90 days after filing, in line with GDPR or India's DPDP Act) and add a scheduled purge.

## Production & Engineering Standards
- **Privacy-Safe Structured Logging:** Every classification, completed form and approval writes one JSON log line with the document ID, status, latency and cost, and no document content. A shared redaction filter ([`log_setup.py`](src/docflow/log_setup.py)) scrubs URL query strings, `Authorization` headers, API keys, emails, and phone numbers before log emission, verified by unit tests ([`test_logging.py`](tests/unit/test_logging.py)).
- **Automated Tenant & Solution Scrubbing:** [`scripts/scrub_solution.py`](scripts/scrub_solution.py) runs in pre-commit and CI to block tenant GUIDs, environment URLs, and personal emails across all exported [`powerplatform/`](powerplatform/) artifacts.
- **Deterministic Filing & Approval Guardrails:** Required SharePoint metadata checks, per-type human approval limits, and idempotent `source_message_id` handling live in Python ([`filing_rules.py`](src/docflow/filing_rules.py)) so prompt injection inside documents cannot bypass compliance gates.
- **Automated Quality Gates & Offline Evals:** Every pull request runs `ruff`, `mypy --strict`, `pytest` (`>= 80%` branch coverage gate), real PostgreSQL tests, a 20-document classification/routing benchmark ([`evals/dataset.json`](evals/dataset.json)), `gitleaks`, `pip-audit`, a banned-word check, Docker build + Trivy image scan, and Terraform validation ([`ci.yml`](.github/workflows/ci.yml)).
- **Least-Privilege Data & Zero-Secret Azure Delivery:** Database migrations ([`migrations/`](migrations/)) enforce a least-privilege application role, `compose.yaml` binds ports strictly to `127.0.0.1`, and [`deploy.yml`](.github/workflows/deploy.yml) gates releases on CI using SHA-pinned actions and passwordless Azure OIDC against [`infra/`](infra/) Terraform.
- **Kill Switch & Rate Limit:** `AUTOMATION_PAUSED=true` stops automatic filing within a minute without a redeploy, and every `/api/*` call is rate-limited per client ([`api.py`](src/docflow/api.py), [operations guide](docs/operations.md#pause-automation-kill-switch)).

## Adapting This for Your Team
This codebase is built for rapid enterprise customization: import the scrubbed Copilot Studio topic, Adaptive Card, Custom Connector, and Power Automate flow into your Microsoft 365 tenant, switch `SHAREPOINT_BACKEND=graph` and `PROVIDER=azure_foundry` via environment variables, map your SharePoint libraries and approval thresholds in `filing_rules.py`, and deploy into your Azure subscription with `infra/`.

---
*All company names, documents, SharePoint libraries, and contacts belong to fictional Swanvik Group and use synthetic data.*

**Hire me:** [Upwork](https://www.upwork.com/freelancers/~01415381fb8bfbf8bb) · [LinkedIn](https://www.linkedin.com/in/vivektmore/) · vivektmore@gmail.com
