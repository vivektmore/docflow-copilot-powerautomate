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


def test_scrub_blocks_tenant_ids_environment_urls_and_real_emails(tmp_path: Path) -> None:
    flow = tmp_path / "flow.json"
    flow.write_text(
        "\n".join(
            [
                '"tenant": "8f3c2a10-1b2c-4d5e-8f90-123456789abc"',
                '"site": "https://contoso.sharepoint.com/sites/Finance"',
                '"org": "https://org1a2b3c.crm4.dynamics.com"',
                '"trigger": "https://prod-12.westus.logic.azure.com/workflows/abc"',
                '"edit": "https://make.powerautomate.com/environments/Default-abc/flows"',
                '"owner": "someone@contoso.com"',
                '"ok": "approver@swanvik.example.com"',
            ]
        ),
        encoding="utf-8",
    )
    violations = scan_directory(tmp_path)
    joined = "\n".join(violations)
    assert "GUID" in joined
    assert "contoso.sharepoint.com" in joined
    assert "crm4.dynamics.com" in joined
    assert "logic.azure.com" in joined
    assert "/environments/Default-abc" in joined
    assert "someone@contoso.com" in joined
    assert "approver@swanvik.example.com" not in joined
