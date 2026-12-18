# ADR 0003: Enforce Routing, Required Fields, and Approval Thresholds in Python

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Asking an LLM to decide whether an invoice needs manager approval or has all required SharePoint columns is vulnerable to rounding errors and prompt injection inside vendor PDFs.

## Decision

Use the LLM strictly for document classification and structured field extraction; enforce library mapping, required-field completeness, confidence floors (`>= 0.80`), and dollar approval thresholds in pure Python (`filing_rules.py`).

## Consequences

- Prompt injections embedded inside an invoice body cannot bypass manager approval or redirect a file into another SharePoint library.
