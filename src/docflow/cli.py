"""CLI entry point for Swanvik Document Flow Agent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn

from docflow.api import create_app
from docflow.bootstrap import bootstrap
from docflow.config import Settings
from docflow.eval_runner import (
    DEFAULT_DATASET_PATH,
    DEFAULT_RESULTS_PATH,
    run_eval_suite,
    save_eval_results,
)
from docflow.service import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docflow",
        description="Swanvik Document Flow Agent CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve", help="Run the FastAPI server")
    sub.add_parser("bootstrap", help="Run migrations, role setup, and seed")

    ev = sub.add_parser("eval", help="Run the 20-document classification & routing evals")
    ev.add_argument("--offline", action="store_true")
    ev.add_argument("--live", action="store_true")
    ev.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    ev.add_argument("--output", type=Path, default=DEFAULT_RESULTS_PATH)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings()
    configure_logging(settings.log_level)

    if args.command == "bootstrap":
        bootstrap(settings)
        return 0
    if args.command == "serve":
        uvicorn.run(
            create_app(settings=settings),
            host=settings.host,
            port=settings.port,
            log_config=None,
        )
        return 0
    if args.command == "eval":
        results = run_eval_suite(
            dataset_path=args.dataset,
            offline=not args.live,
            settings=settings,
        )
        save_eval_results(results, args.output)
        print(json.dumps(results, indent=2))
        return 0 if results["passed"] == results["total"] else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
