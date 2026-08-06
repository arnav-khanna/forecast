# Business Plan Data Acquisition API

A dependency-free local API for collecting an auditable, detailed business-plan
intake and producing a reviewable hand-off to the sibling financial forecasting
engine.

It captures the full operating story—not just a revenue-growth number—across:

1. Executive Summary
2. Company Overview
3. Problem and Opportunity
4. Product or Service
5. Business Model
6. Market Analysis
7. Sales and Marketing Strategy
8. Operations Plan
9. Team and Organisation
10. Financial Performance
11. Forecast and Scenarios
12. Funding Requirement and Use of Funds
13. Risks and Mitigations
14. Milestones and Implementation Plan

Each section contains nested, typed parameters for evidence, source documents,
metrics, money, people, risks, milestones, historical financials, and scenario
assumptions. The machine-readable contract is available from `GET /v1/schema`.

## Forecasting boundary

An intake can still be created and reviewed independently. Its
`GET /v1/intakes/{id}/forecast-inputs` endpoint produces an explicit review
hand-off:

- supported `sales_growth` and `annual_assumptions` values;
- scenario context, historical financial context, and source references; and
- `requires_human_review: true`.

The separate `business_plan_api.pipeline` command can run supplied MIS workbooks
through the sibling forecast engine, then ingest the returned workbook. It does
not turn narrative claims into unreviewed model overrides; the model retains its
own source-lineage, unit, accounting, and predictive-evidence controls.

## Quick start

Requires Python 3.9 or newer. No third-party packages are required.

```bash
cd /Users/rajivkhanna/Downloads/prediction_model/outline
python3 -m business_plan_api --port 8080 --data-dir data
```

In a second terminal, inspect the complete contract:

```bash
curl http://127.0.0.1:8080/v1/schema
curl http://127.0.0.1:8080/v1/templates/intake
```

Create an intake from the included example:

```bash
curl -X POST http://127.0.0.1:8080/v1/intakes \
  -H 'Content-Type: application/json' \
  --data-binary @examples/example-intake.json
```

## Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness check. |
| `GET` | `/v1/schema` | Full nested intake contract. |
| `GET` | `/v1/templates/intake` | Minimal valid starter payload. |
| `GET` | `/v1/intakes` | List locally stored intake metadata. |
| `POST` | `/v1/intakes` | Validate and create a full intake. |
| `GET` | `/v1/intakes/{id}` | Retrieve a stored intake and its hand-off. |
| `PUT` | `/v1/intakes/{id}` | Replace a full intake after validation. |
| `PUT` | `/v1/intakes/{id}/sections/{section}` | Replace one named section after validation. |
| `GET` | `/v1/intakes/{id}/forecast-inputs` | Retrieve reviewed forecasting hand-off. |

Records are stored as local JSON under `data/` by default. This directory is
ignored by Git. The API deliberately exposes no delete endpoint.

## One command: MIS → forecast → readable business-plan record

Give the pipeline a company name, one or more MIS files, and a requested
12–36-month horizon. It calls the existing `financial_forecasting` module,
ingests the resulting forecast workbook, and writes a separate run folder.

```bash
python3 -m business_plan_api.pipeline \
  --company-name "Acme Retail" \
  --entity-id acme_retail \
  --company-data examples/company-details.json \
  --mis /absolute/path/to/FY23.xlsx \
  --mis /absolute/path/to/FY24.xlsx \
  --horizon 24 \
  --output-dir data/runs
```

Use `--api-url http://127.0.0.1:8080` to submit the finished intake to a
running API. Without it, the API record is saved locally within the run folder.

Each run contains:

- `forecast/forecast_<entity-id>.xlsx` — the model’s review workbook;
- `forecast/forecast.json` — the model’s structured output;
- `business_plan_api/<intake-id>.json` — the full Business Plan API record;
- `ingestion-coverage.json` — every source cell sent and any omissions; and
- `run-manifest.json` — input filenames, horizon, generated paths, record ID,
  and the exact forecast command.

`--company-data` is optional. It may contain only `company`, `sections`,
`sources`, and `submission_notes`; see
[`examples/company-details.json`](examples/company-details.json). The supplied
details are merged with the source-derived forecast data and validated against
the same API contract.

## Ingest a forecast workbook

The ingestion pipeline retains every populated or formula-driven cell from a
forecast workbook in `model_output_import`, including all eight review sheets.
It additionally creates `forecast_insights`: a labelled, human-readable view
of scenario sales/growth/margins/EBITDA, monthly line-item forecasts, scenario
line items, diagnostics, material confidence intervals, assumptions, controls,
and items requiring review. It also writes a cell-by-cell coverage report.

```bash
python3 -m business_plan_api.ingest \
  ../model/outputs/forecast_1C_2013_2014_2015.xlsx \
  --entity-id 1C_2013_2014_2015 \
  --legal-name "1C" \
  --data-dir data
```

To send through a running API rather than write directly to local storage:

```bash
python3 -m business_plan_api.ingest ../model/outputs/forecast_1C_2013_2014_2015.xlsx \
  --api-url http://127.0.0.1:8080 --data-dir data
```

With direct storage, the intake record is saved as `data/<intake-id>.json`.
With `--api-url`, the intake is saved by the running API in its configured data
directory. In both modes, the report is saved as
`data/<workbook-name>-ingestion-report.json` unless `--report` is specified.
The report lists every source cell marked `sent_raw_archive` or
`sent_and_semantically_mapped`, plus any `not_sent` entries. `forecast_insights`
contains only values from labelled tables; it never guesses meaning for an
unlabelled cell. A complete import reports zero not-sent parameters.

## Input rules

- Every record requires `company.entity_id`, legal name, reporting currency,
  reporting unit, fiscal-year start month, and as-of date.
- Use ISO currency codes, decimal growth rates (`0.10` means 10%), and
  ISO dates (`YYYY-MM-DD`).
- Money values always include amount, currency, and scale; sources should be
  attached wherever an assumption is material.
- Unknown fields are rejected, preventing silent typos and unreviewed inputs.
- Do not store confidential source workbooks, credentials, or personal data in
  the API's development data directory.

## Documentation

- [API reference](docs/API.md)
- [Section and parameter guide](docs/SCHEMA.md)
- [Forecast-model mapping](docs/MODEL_MAPPING.md)
- [Implementation plan](PLAN.md)
- [Formal verification record](formal_check.md)

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q business_plan_api
```

The repository-root proprietary [non-commercial, no-modifications licence](../LICENSE)
applies to this project. Commercial use, redistribution, and code changes
require Arnav Khanna's prior written permission.

## Community and support

Read the repository [development guide](../docs/DEVELOPMENT.md) before making
a change. Contributions follow [CONTRIBUTING.md](../CONTRIBUTING.md), public
participation follows the [Code of Conduct](../CODE_OF_CONDUCT.md), and
vulnerabilities must be reported through [SECURITY.md](../SECURITY.md). For
usage help, see [SUPPORT.md](../SUPPORT.md). Never include confidential
workbooks, local data records, credentials, or personal data in public issues.
