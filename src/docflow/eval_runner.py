"""Evaluation harness for the 20-document Swanvik Group classification & routing dataset."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docflow.config import Settings
from docflow.db import build_engine, build_session_factory
from docflow.models import Base, ClassifyDocumentRequest
from docflow.providers import FakeFoundryProvider, FoundryProvider, build_provider
from docflow.service import DocFlowService
from docflow.sharepoint import LocalSharePointClient

DEFAULT_DATASET_PATH = Path(__file__).resolve().parents[2] / "evals" / "dataset.json"
DEFAULT_RESULTS_PATH = Path(__file__).resolve().parents[2] / "evals" / "latest_results.json"


def run_eval_suite(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    offline: bool = True,
    settings: Settings | None = None,
) -> dict[str, Any]:
    cases: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))["cases"]
    cfg = settings or Settings(provider="fake", sharepoint_backend="local")
    provider: FoundryProvider = FakeFoundryProvider() if offline else build_provider(cfg)

    passed = 0
    results_list: list[dict[str, Any]] = []
    total_latency = 0

    for case in cases:
        engine = build_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        svc = DocFlowService(
            session_factory=build_session_factory(engine),
            provider=provider,
            sharepoint=LocalSharePointClient(),
            settings=cfg,
        )
        req = ClassifyDocumentRequest(
            filename=str(case["filename"]),
            subject=str(case.get("subject", "")),
            content_text=str(case["content_text"]),
            source_message_id=case.get("source_message_id"),
        )
        outcome = svc.classify_and_process(req)
        total_latency += outcome.latency_ms

        failures: list[str] = []
        exp = case["expect"]
        if outcome.doc_type != exp["doc_type"]:
            failures.append(f"doc_type: expected {exp['doc_type']}, got {outcome.doc_type}")
        if outcome.status != exp["status"]:
            failures.append(f"status: expected {exp['status']}, got {outcome.status}")
        if outcome.target_library != exp["target_library"]:
            failures.append(
                f"library: expected {exp['target_library']}, got {outcome.target_library}"
            )
        for mf in exp.get("missing_fields", []):
            if mf not in outcome.missing_fields:
                failures.append(f"missing_field {mf!r} not detected")

        ok = len(failures) == 0
        if ok:
            passed += 1
        results_list.append(
            {
                "id": case["id"],
                "passed": ok,
                "failures": failures,
                "latency_ms": outcome.latency_ms,
            }
        )
        engine.dispose()

    total = len(cases)
    return {
        "measured_at": datetime.now(UTC).date().isoformat(),
        "mode": "offline" if offline else "live",
        "provider": provider.name,
        "model": provider.model_name,
        "total": total,
        "passed": passed,
        "pass_rate_pct": round((passed / max(1, total)) * 100.0, 1),
        "avg_latency_ms": round(total_latency / max(1, total), 1),
        "cases": results_list,
    }


def save_eval_results(results: dict[str, Any], path: Path = DEFAULT_RESULTS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
