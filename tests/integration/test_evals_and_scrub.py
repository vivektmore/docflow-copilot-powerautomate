"""Integration tests for the 20-document eval suite and Power Platform scrub gate."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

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


def test_powerplatform_files_parse_and_handle_every_waiting_status() -> None:
    pp_dir = Path(__file__).resolve().parents[2] / "powerplatform"
    topic = yaml.safe_load((pp_dir / "copilot-studio/topics/file-document.yaml").read_text("utf-8"))
    route = next(a for a in topic["beginDialog"]["actions"] if a["id"] == "route_outcome")
    assert [c["condition"] for c in route["conditions"]] == [
        f'=Topic.FilingStatus = "{status}"'
        for status in ("filed", "needs_info", "awaiting_approval")
    ]
    for file in pp_dir.rglob("*.json"):
        json.loads(file.read_text("utf-8"))


def test_each_attachment_of_an_email_gets_its_own_message_id() -> None:
    pp_dir = Path(__file__).resolve().parents[2] / "powerplatform"
    flow = json.loads((pp_dir / "power-automate/outlook-intake-flow.json").read_text("utf-8"))
    loop = flow["definition"]["actions"]["For_each_attachment"]["actions"]
    body = loop["Classify_and_File_Document"]["inputs"]["parameters"]["body"]
    assert "items('For_each_attachment')?['id']" in body["source_message_id"]
