# Changelog

All notable changes to this project are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Email the owner when the app fails (#26)
- Add kill switch, rate limit, CodeQL, SBOM and security policy (#25)

### Fixed

- Log each step and check health after a deploy (#22)

### Documentation

- Add jump links under the README video
- Order README sections by build lifecycle (#29)
- Merge the two production sections into one (#28)
- Show code scanning, SBOM, security policy and kill switch in the readiness table (#27)
- Add production readiness table and operations guide (#23)
- Add Upwork link to the hire section (#24)
- Link the walkthrough video (#21)
- Compress the README GIF so the page loads faster (#20)

## [1.0.1] - 2026-12-20

### Fixed

- Tie card answers to the document they were shown for (#18)

### Maintenance

- Release 1.0.1 (#19)

## [1.0.0] - 2026-12-20

### Added

- Teams-style workbench, Power Platform fixes and release 1.0.0 (#17)
- Add PII/secret log redaction and prepare workflow hardening parity (#8)
- Initial implementation of m365-docflow-agent

### Changed

- Rename references to docflow-copilot-powerautomate (#14)

### Fixed

- Find migrations in the container and run the quick start in CI (#13)
- Fail closed on unreadable amounts and harden settings (#10)
- Set logs_destination, ignore app image drift, and upgrade azurerm to ~> 5.16 (#6)
- Use psycopg sql.Literal for role DDL and --no-cov on Postgres CI step

### Documentation

- Use the new repository name in the remaining places (#15)
- Add Production & Engineering Standards and team customization sections (#9)

### Build and CI

- Commit the Terraform provider lockfile and init with -lockfile=readonly (#12)
- Pin actions to SHAs and add pip-audit, Trivy and banned-word checks (#11)
- Bump types-pyyaml from 6.0.12.20261206 to 6.0.12.20261215 (#7)
- Bump astral-sh/uv from 0.13.15 to 0.14.0 (#5)

### Maintenance

- Set the monthly budget in the billing currency (#16)
- Align dependabot, workflows, and pre-commit with reference repos

