"""Integration tests for the 20-document eval suite and Power Platform scrub gate."""

from __future__ import annotations

from pathlib import Path

from docflow.eval_runner import run_eval_suite
from scripts.scrub_solution import scan_directory


def test_offline_eval_suite_passes_all_20_cases() -> None:
    res = run_eval_suite(offline=True)
    assert res["total"] == 20
    assert res["passed"] == 20, [c for c in res["cases"] if not c["passed"]]


def test_powerplatform_directory_has_zero_tenant_leaks() -> None:
    pp_dir = Path(__file__).resolve().parents[2] / "powerplatform"
    assert scan_directory(pp_dir) == []
