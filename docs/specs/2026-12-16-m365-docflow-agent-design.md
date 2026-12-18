# Swanvik Document Flow Agent — Design Specification

- **Status:** Accepted
- **Date:** 2026-12-16
- **Reference business:** Swanvik Group (fictional multi-business operating group; all data is synthetic)

## 1. Problem & Scope

Microsoft 365 organizations receive invoices, vendor contracts, purchase orders, and onboarding forms through Outlook and Teams. Filing them into the right SharePoint document library with accurate metadata columns is slow and error-prone, while pure low-code flows struggle with unstructured text, missing fields, and measurable accuracy.

**In scope:**
- **Azure AI Foundry Reasoning API (FastAPI + Python 3.12):** Classifies incoming documents (`invoice`, `contract`, `purchase_order`, `hr_onboarding`, `unknown`), extracts structured metadata, checks confidence and required fields, builds Teams Adaptive Card prompts for missing fields, enforces manager approval thresholds, and files approved documents into SharePoint.
- **Power Platform Custom Connector (`powerplatform/custom-connector/swagger.json`):** OpenAPI 2.0 specification ready to import into Copilot Studio and Power Automate with API-key authentication.
- **Copilot Studio Topics & Adaptive Cards (`powerplatform/copilot-studio/`):** Declarative topic definitions for Teams users to submit documents, supply missing metadata fields, and approve high-value items.
- **Power Automate Outlook Intake Flow (`powerplatform/power-automate/outlook-intake-flow.json`):** Triggered on Outlook emails with attachments; calls the Custom Connector and branches on `filed`, `needs_info`, or `awaiting_approval`.
- **SharePoint Backend Protocol (`SharePointClient`):** `graph` (Microsoft Graph API v1.0) for live M365 tenants and `local` (Postgres-backed simulator) for zero-key `docker compose up` and CI.
- **Tenant-ID Scrubbing Gate (`scripts/scrub_solution.py`):** Automated CI check guaranteeing no tenant GUIDs, real domains, or secrets ever leak into exported Power Platform files.
- **20-Document Evaluation Harness (`evals/dataset.json`):** Measures classification accuracy, metadata extraction F1, missing-field detection, approval gating, and prompt-injection resistance.

## 2. Architecture

```text
Outlook (Power Automate) & Teams (Copilot Studio)
        │  Custom Connector (OpenAPI 2.0 + X-API-Key)
        ▼
  Swanvik Document Flow API (FastAPI on Azure Container Apps)
    ├── Idempotency check (source_message_id + SHA-256 content hash)
    ├── FoundryProvider Protocol (azure_foundry | ollama | fake)
    ├── Deterministic Filing Rules (filing_rules.py)
    │     ├── Library routing (Finance/Invoices, Legal/Contracts, ...)
    │     ├── Required metadata validation -> Adaptive Card for missing fields
    │     └── Value approval thresholds (Invoices >= $10k, Contracts >= $25k)
    └── SharePointClient Protocol (graph | local)
        │
        ▼
  PostgreSQL 16 (documents, sharepoint_files, approvals, audit_log)
```

## 3. Routing & Governance Rules

| Document Type | Target SharePoint Library | Required Metadata Fields | Approval Threshold |
|---|---|---|---|
| `invoice` | `Finance/Invoices` | `vendor_name`, `invoice_number`, `total_amount_usd`, `due_date`, `cost_center` | `>= $10,000` |
| `contract` | `Legal/Contracts` | `counterparty`, `effective_date`, `renewal_date`, `contract_value_usd`, `owner_email` | `>= $25,000` |
| `purchase_order` | `Operations/PurchaseOrders` | `vendor_name`, `po_number`, `total_amount_usd`, `cost_center` | `>= $15,000` |
| `hr_onboarding` | `HR/Onboarding` | `employee_name`, `department`, `start_date` | Always manual review if low confidence |
| `unknown` / confidence `< 0.80` | `Intake/ManualReview` | — | Routed to manual review |

## 4. Guardrails & Failure Modes

| Failure mode | Handling |
|---|---|
| Duplicate Power Automate trigger | Unique constraint on `documents.source_message_id` and content hash dedup returns existing record idempotently. |
| Missing required metadata | Returns `status="needs_info"` with exact `missing_fields` and a Teams Adaptive Card payload; refuses to file incomplete records. |
| High-value invoice or contract | Deterministic threshold check holds filing in `status="awaiting_approval"` until a manager approves via Teams/API. |
| Prompt injection inside document body | System prompt isolates document content as untrusted text; deterministic rules enforce thresholds and library mapping regardless of LLM text. |
| Tenant IDs in Power Platform exports | `scripts/scrub_solution.py --check` fails CI if any non-placeholder GUID or real secret pattern appears in `powerplatform/`. |
| Azure AI Foundry outage | Bounded `tenacity` retries; on failure, routes document safely to `Intake/ManualReview` with an audit log entry. |
