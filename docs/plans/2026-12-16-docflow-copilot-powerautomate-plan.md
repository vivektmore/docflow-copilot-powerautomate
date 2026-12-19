# Implementation Plan — Swanvik Document Flow Agent (`docflow-copilot-powerautomate`)

> Companion to `docs/specs/2026-12-16-docflow-copilot-powerautomate-design.md`.

## Phase 1: Foundation, Scrubbing Guard & Power Platform Artifacts
- Initialize `pyproject.toml` (Python 3.12, `uv`, `ruff`, `mypy --strict`, `pytest-cov >= 80%`).
- Author scrubbed Power Platform files (`custom-connector/swagger.json`, `copilot-studio/topics/file-document.yaml`, `copilot-studio/cards/missing-fields-card.json`, `power-automate/outlook-intake-flow.json`).
- Build `scripts/scrub_solution.py --check` to block tenant GUIDs or personal emails in CI and pre-commit.
- Verify: `uv run python scripts/scrub_solution.py --check`.

## Phase 2: Deterministic Filing Rules & Pluggable Backends
- Implement `filing_rules.py` (SharePoint library routing, required metadata columns, Adaptive Card generator, `$10,000` human approval threshold).
- Implement `providers.py` (`FakeFoundryProvider`, `AzureFoundryProvider`, `OllamaProvider`) and `sharepoint.py` (`LocalSharePointClient`, `GraphSharePointClient`).
- Verify: `uv run pytest tests/unit/`.

## Phase 3: Service Workflow, API & Teams/SharePoint Workbench UI
- Implement `service.py` (idempotent classify -> missing-field pause -> complete -> approval gate -> SharePoint filing) and `api.py` + `static/index.html`.
- Implement Alembic migration `0001_initial.py` (`docflow_rw` role) and `bootstrap.py`.
- Verify: `uv run pytest tests/integration/test_api.py`.

## Phase 4: Evals, Containerization & Cloud Infra
- Build 20-document classification, routing, and prompt-injection eval suite (`evals/dataset.json`, `eval_runner.py`).
- Add `Dockerfile` (uid 10001), `compose.yaml`, `scripts/smoke.py`, Terraform (`infra/`), and GitHub Actions (`ci.yml`, `deploy.yml`).
- Verify: `uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run python scripts/scrub_solution.py --check && uv run pytest && uv run docflow eval --offline`.
