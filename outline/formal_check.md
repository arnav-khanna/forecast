# Formal Check

## Scope

Verification for the initial Business Plan Data Acquisition API release.

## Assertions and evidence

- The public contract includes all fourteen requested business-plan sections,
  each with nested, typed parameters and reusable money, metric, source,
  person, risk, and milestone objects.
- A complete intake requires company identity, currency, unit, fiscal calendar,
  and as-of date. Unknown fields, invalid dates, incorrect types, invalid
  enum values, and invalid numeric bounds are rejected before persistence.
- `POST /v1/intakes`, record retrieval, forecasting hand-off retrieval, full
  replacement, and named-section replacement are implemented as JSON routes.
- JSON records are written atomically to a local Git-ignored data directory;
  the API exposes no delete endpoint.
- Forecast hand-off only exposes the sibling model's supported management
  overrides and always sets `requires_human_review` to true.

## Verification result

- `python3 -m compileall -q business_plan_api`: passed.
- `python3 -m unittest discover -s tests -v`: 8 tests passed.
- The example intake validated successfully and produced entity `example_001`,
  12% Sales-growth context, and an annual direct-input assumption of 24.0.

## Workbook-ingestion verification

- `forecast_1C_2013_2014_2015.xlsx` was ingested into a business-plan record.
- All 17,671 populated or formula-driven cells across Summary, Growth Design,
  Forecast, Scenarios, Diagnostics, Intervals, Assumptions, and Checks were
  retained in `model_output_import`.
- Coverage report: 17,671 sent, four safe semantic mappings, and zero not sent.
- The full 17,671-cell archive was also submitted through `POST /v1/intakes`
  to a live local API server: HTTP 201 Created; the persisted intake contained
  all eight worksheets and the same zero-omission coverage result.

## Readable extraction and automated-pipeline verification

- `forecast_insights` is schema-validated and contains only labelled-table
  values: executive status, scenarios, line items, diagnostics, material
  intervals, assumptions, controls, and review items. Raw cells remain in the
  full archive, so unlabelled cells are not guessed or discarded.
- The pipeline test verifies that company details survive the merge, the
  requested horizon is passed to the model command, the model-returned workbook
  is ingested, and the forecast, record, coverage report, and manifest exist.
- A real three-file MIS run (`1C_FY13.xlsx`, `1C_FY14.xlsx`, `1C_FY15.xlsx`)
  completed at a 12-month horizon. It retained all 9,712 populated/formula
  cells, mapped 2,874 cells into the readable layer, and reported zero omitted
  source cells.
- The new complete payload, including `forecast_insights`, was submitted to a
  live local API server and received HTTP 201 Created (9,712 source cells,
  zero omissions, ten readable insight groups).
