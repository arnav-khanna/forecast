# Changelog

All notable repository-level changes are documented here. Component-specific
implementation records remain in `model/changelog.md`, `outline/changelog.md`,
and `website/changelog.md`.

This project follows the spirit of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Local forecast data-review visualisation and an optional, user-confirmed
  Gemini 3 Flash business-plan generator. The feature keeps the Excel workbook
  local, validates structured generated output, and records its data-sharing
  boundary in the dashboard documentation.
- A proprietary licence owned by Arnav Khanna. It permits only unmodified,
  private, internal, non-commercial evaluation; commercial use, redistribution,
  hosting, and modifications require prior written permission.
- Community documentation covering architecture, development, contribution,
  support, security, and release notes.
- Cross-component continuous integration for the parser, forecasting engine,
  Business Plan API, and dashboard.

### Changed

- Replaced the dynamic GitHub Actions badge with an accurate local-verification
  badge because a GitHub-hosted-runner outage can otherwise display a stale
  failure despite no project test step having executed.
- Replaced the prior MIT references with the proprietary licensing terms and
  made contribution guidance permission-based.
- Updated GitHub Actions to current Node.js-24-based releases to remove the
  deprecated Node.js 20 action-runtime warnings.
- Standardised GitHub issue and pull-request guidance around local-first data
  handling, auditability, and financial-model review.
- Corrected the Python CI fixture path so the forecasting tests receive the
  parser JSON they are designed to validate.

## [0.1.0] - 2026-08-05

### Added

- MIS XLSX parser, dependency-aware financial forecasting engine, business-plan
  ingestion API, and local Forecast Studio dashboard.
