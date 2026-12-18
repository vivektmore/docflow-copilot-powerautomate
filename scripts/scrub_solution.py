"""Verify that Power Platform artifacts contain no leaked tenant GUIDs or real email addresses."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

GUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ALLOWED_EMAIL_DOMAINS = {"example.com", "swanvik-group.example.com"}


def scan_directory(directory: Path) -> list[str]:
    """Return a list of violation descriptions found under powerplatform/."""
    violations: list[str] = []
    if not directory.exists():
        return violations
    for path in sorted(directory.rglob("*")):
        if path.is_dir():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in GUID_RE.findall(line):
                violations.append(f"{path}:{lineno}: potential tenant/environment GUID {match}")
            for email in EMAIL_RE.findall(line):
                domain = email.split("@", maxsplit=1)[1].lower()
                if domain not in ALLOWED_EMAIL_DOMAINS:
                    violations.append(f"{path}:{lineno}: non-example email {email}")
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check powerplatform/ for tenant IDs or emails.")
    parser.add_argument("--check", action="store_true", help="Fail with exit code 1 on violations")
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "powerplatform",
    )
    args = parser.parse_args(argv)
    violations = scan_directory(args.dir)
    if violations:
        for item in violations:
            print(f"SCRUB VIOLATION: {item}", file=sys.stderr)
        return 1 if args.check else 0
    print(f"Scrub check passed: 0 violations in {args.dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
