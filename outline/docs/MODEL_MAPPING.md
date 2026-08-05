# Forecasting-Model Mapping

The data-acquisition API is upstream of `../model/financial_forecasting`. It
does not replace workbook parsing or the model's statistical and accounting
controls.

| Intake field | Hand-off field | Model use |
| --- | --- | --- |
| `company.entity_id` | `entity_id` | Entity identifier passed to the forecast engine. |
| currency/unit/fiscal month | metadata | Reviewer checks source compatibility. |
| `forecast_horizon_months` | `forecast_horizon_months` | Intended horizon, 1–60 months. |
| `base_case.annual_revenue_growth_rate` | `supported_model_overrides.sales_growth` | Optional management Sales override. |
| `base_case.annual_line_item_assumptions` | `supported_model_overrides.annual_assumptions` | Annual values for blank direct inputs. |
| scenario/sensitivity inputs | `scenario_context` | Reviewer context; not auto-executed. |

## Required review

1. Confirm genuine monthly source data and compatible currency, units, fiscal
   calendar, entity ID, and reporting scope.
2. Compare management growth assumptions with the model's evidence-led output.
3. Never override calculated rows or percentages.
4. Retain sources, approval status, and intake record with forecast output.

The mapping always includes `requires_human_review: true`; accounting
reconciliation confirms formula consistency, not future forecast accuracy.

## Complete workbook retention

`model_output_import` retains every populated cell and formula from Summary,
Growth Design, Forecast, Scenarios, Diagnostics, Intervals, Assumptions, and
Checks. This archive is separate from semantic mapping so no workbook parameter
is silently discarded just because it does not fit a current forecast override.

## Readable forecast interpretation

`forecast_insights` is the decision-readable complement to the raw archive.
It maps only explicitly labelled cells/tables into executive status, next-
12-month scenario sales/growth/margins/EBITDA, limitations, base-case monthly
line items, scenario line items, diagnostics, material confidence intervals,
assumptions, controls, and review items. Ratio values displayed as margins are
converted from the model’s decimal representation to a 0–100 percentage for
the business-plan API; growth stays decimal because that is the input contract.

The coverage report marks every retained cell as either
`sent_raw_archive` or `sent_and_semantically_mapped`; `not_sent` is empty for
a complete import.

## Automated source-to-output route

`business_plan_api.pipeline` runs the existing parser-integrated forecasting
engine against the supplied MIS files before invoking workbook ingestion. It
passes the entity ID and the requested 12–36 month horizon unchanged to the
model and preserves the model-generated XLSX/JSON, the Business Plan API
record, the coverage report, and a manifest in one isolated run directory.
