# docflow-copilot-powerautomate

Swanvik Document Flow Agent: Microsoft 365 Copilot Studio, Power Automate, and Azure AI Foundry
document classification, missing-field elicitation, approval gating, and SharePoint filing service.

Swanvik Group is a fictional operating group used as the reference business; all data is synthetic.

## Commands

- Setup: `uv sync --locked`
- Test (unit + API + eval): `uv run pytest`
- Test (Postgres Testcontainers): `uv run pytest -m postgres --no-cov`
- Test (live Compose E2E): `uv run pytest -m e2e tests/e2e -v --no-cov`
- Lint & format: `uv run ruff check .` and `uv run ruff format --check .`
- Type-check: `uv run mypy`
- Tenant scrub check: `uv run python scripts/scrub_solution.py --check`
- Evaluations: `uv run docflow eval --offline` (or `--live` with Azure Foundry/Ollama)
- Run locally: `cp .env.example .env && docker compose up --build`

## Conventions

- All Power Platform artifacts under `powerplatform/` must be free of real tenant IDs, client secrets, or personal emails; CI enforces this via `scripts/scrub_solution.py --check`.
- Deterministic routing, required-field validation, and approval thresholds live in `filing_rules.py`, never delegated solely to LLM prompts.
- Inbound documents are deduplicated by `source_message_id` and content hash.
- Never commit `.env` or secrets. Do not use words like "demo", "portfolio", "sample project", or "freelance" in committed files.
