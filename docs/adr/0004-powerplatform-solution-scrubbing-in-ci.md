# ADR 0004: Automated Tenant-ID Scrubbing Gate in CI

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Exported Power Platform solutions, connectors, and cloud flows routinely embed Azure AD tenant GUIDs, environment IDs, and connection owner emails.

## Decision

Store parameterized Power Platform definitions under `powerplatform/` and run `scripts/scrub_solution.py --check` in pre-commit and GitHub Actions CI to fail on any real GUID or non-example email address.

## Consequences

- Public repositories stay free of accidental tenant identifiers.
