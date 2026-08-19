# Forecast Studio

[![Local verification](https://img.shields.io/badge/Local%20verification-passed-brightgreen.svg)](#verification)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-red.svg)](LICENSE)

Forecast Studio is a local-first, auditable financial-planning platform. It
converts structured MIS workbooks into a finance-ready data model, produces a
dependency-aware monthly forecast, and presents the result through a business
plan API and browser dashboard.

The project is designed for traceability rather than black-box prediction:
reported inputs are forecast; formula-derived financial rows are reconstructed
from preserved accounting logic; source lineage, checks, assumptions, and
uncertainty are retained in the output.

## Components

| Component | Purpose | Main documentation |
| --- | --- | --- |
| [`parser/`](parser/) | Extracts the standard MIS XLSX format into validated, readable JSON. | [Parser guide](parser/README.md) |
| [`model/`](model/) | Builds monthly base, conservative, and aggressive forecasts and reconciles accounting formulas. | [Model guide](model/README.md) |
| [`outline/`](outline/) | Ingests forecast output into a structured business-plan record and API. | [API guide](outline/README.md) |
| [`website/`](website/) | Provides local workbook editing, business context entry, forecast submission, and decision-ready results. | [Dashboard guide](website/README.md) |

## Quick start

### 1. Run a forecast from the command line

Requirements: Python 3.9 or newer. The forecasting engine has no runtime
third-party Python dependencies.

```bash
cd model
python3 -m financial_forecasting \
  ../parser/input/MIS_Filled_Sample.xlsx \
  --entity-id company_001 \
  --horizon 12 \
  --output-dir outputs
```

### 2. Run the local dashboard

Requirements: Python 3.9+ and Node.js 22.13+.

```bash
# Terminal 1
cd website
python3 dashboard_server.py

# Terminal 2
cd website
npm ci
npm run dev
```

Open `http://127.0.0.1:3000`. Forecasting and the financial-review dashboard
run locally and do not require ChatGPT or the OpenAI API. An optional,
user-confirmed Gemini business-plan generator can be enabled with a server-side
Google AI Studio key; see the [dashboard guide](website/README.md).

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — data flow, boundaries, and outputs.
- [Development guide](docs/DEVELOPMENT.md) — setup, verification, and pull-request expectations.
- [Forecast methodology](website/FORECAST_METHODOLOGY.md) — candidate models, scenarios, guardrails, and limitations.
- [Changelog](CHANGELOG.md) — repository-level release notes.
- [Security policy](SECURITY.md) — report vulnerabilities privately.

## Verification

The current source passes the repository's local CI-equivalent verification:
Python compilation; the parser smoke test; 78 forecasting-engine tests; 8
Business Plan API tests; and dashboard build, render, and lint checks.

The GitHub Actions workflow remains available in
[Actions](https://github.com/arnav-khanna/forecast/actions). A failed Actions
badge may reflect a GitHub-hosted-runner outage rather than a project test
failure; inspect the job steps before treating it as a code regression.

## Data and forecasting safeguards

- Do not commit confidential workbooks, generated forecasts, credentials, or
  personally identifiable information.
- Monthly models reject synthetic monthly allocations derived from annual totals.
- Forecasts are conditional estimates, not investment advice or a guarantee of
  future results.
- Accounting reconciliation demonstrates formula consistency; it does not prove
  predictive accuracy.

## Contributing

Please read [CONTRIBUTING.md](CONTRIBUTING.md), follow the
[Code of Conduct](CODE_OF_CONDUCT.md), and use the GitHub issue and pull-request
templates. Security issues belong in the private process described in
[SECURITY.md](SECURITY.md), not public issues.

## License

Forecast Studio is proprietary software owned by Arnav Khanna. It may be used
only in its unmodified form for private, internal, non-commercial evaluation.
Commercial use, revenue-generating use, redistribution, hosting, and all code
modifications require Arnav Khanna's prior written permission. See the
[full licence terms](LICENSE).
