# API Reference

Base URL: `http://127.0.0.1:8080`

All request and response bodies are UTF-8 JSON. Requests that write data must
have `Content-Type: application/json` and be no larger than 50 MiB. This allows
complete forecast-workbook archives to be retained in one intake record.

## Retrieve the contract

`GET /v1/schema` returns a JSON-schema-like document containing every section,
field, nested property, allowed enum, numerical bound, and description.

`GET /v1/templates/intake` returns a minimal valid envelope with all fourteen
sections present and empty. It is suitable for building a form or API client.

## Create an intake

`POST /v1/intakes`

```json
{
  "company": {
    "entity_id": "example_001",
    "legal_name": "Example Company Pvt Ltd",
    "reporting_currency": "INR",
    "reporting_unit": "lakhs",
    "fiscal_year_start_month": 4,
    "as_of_date": "2026-08-05"
  },
  "sections": {
    "forecast_and_scenarios": {
      "forecast_horizon_months": 24,
      "forecast_frequency": "monthly",
      "base_case": {"annual_revenue_growth_rate": 0.12}
    }
  }
}
```

A successful response returns `201 Created`, a `Location` header, the generated
record ID, the validated intake, and the forecast-input hand-off.

Validation failures return `422 Unprocessable Entity`:

```json
{
  "error": "Validation failed",
  "details": [
    {"path": "$.company.fiscal_year_start_month", "message": "Must be less than or equal to 12"}
  ]
}
```

## Retrieve records

- `GET /v1/intakes` lists IDs and non-sensitive company metadata.
- `GET /v1/intakes/{id}` returns the complete stored record.
- `GET /v1/intakes/{id}/forecast-inputs` returns only the mapping intended for
  review before use in `financial_forecasting`.

## Replace data

`PUT /v1/intakes/{id}` replaces the complete envelope and validates it first.

`PUT /v1/intakes/{id}/sections/{section}` replaces one section. Valid section
names are the fourteen snake-case names from the schema, for example:

```bash
curl -X PUT "http://127.0.0.1:8080/v1/intakes/<id>/sections/risks_and_mitigations" \
  -H 'Content-Type: application/json' \
  --data '{"risks":[{"id":"R-01","category":"market","description":"Demand is slower than planned"}]}'
```

The server validates the complete resulting record after a section update.

## Workbook ingestion

Use `python3 -m business_plan_api.ingest <forecast.xlsx>` to extract every
populated or formula cell from every worksheet. The command creates both a
complete `model_output_import` archive and `forecast_insights`, a structured
human-readable layer drawn only from labelled workbook tables. It maps entity,
unit, fiscal calendar, horizon, scenarios, line-item forecast data, diagnostics,
intervals, assumptions, and controls, then produces a cell-level coverage
report. With `--api-url`, it submits the full archive through `POST /v1/intakes`.
Without it, the command uses the same local record format through `IntakeStore`.

## MIS-to-forecast pipeline

`python3 -m business_plan_api.pipeline` accepts repeated `--mis` workbook
paths, `--company-name`, and a required `--horizon` from 12 through 36. It runs
the sibling model as `python -m financial_forecasting` in its own project
directory, then ingests the returned forecast workbook. The API record includes
any optional `--company-data` JSON details, the readable forecast layer, and
the full source archive. A run manifest records the exact model command and
artifact locations.

## Security and deployment

The included server is a local development reference. It binds to localhost by
default, has no authentication, and writes local JSON files. Put it behind
authenticated TLS infrastructure, encrypted storage, rate limits, and an audit
log before using it in a shared or production environment.
