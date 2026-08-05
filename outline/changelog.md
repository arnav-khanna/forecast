# Changelog

## [Unreleased]

### Added

- Initial dependency-free business-plan data-acquisition API with a detailed
  nested intake contract, local JSON persistence, schema/template endpoints,
  section updates, and reviewed forecast-input mapping.
- Added XLSX forecast-output ingestion. It archives every populated/formula
  cell, creates a cell-by-cell sent/not-sent report, and supports direct local
  persistence or POST submission to a running API.
- Verified end-to-end API submission of the complete 1C forecast workbook:
  17,671 cells from eight sheets were accepted with no omitted source cells.
- Added `forecast_insights`, a typed, human-readable forecast layer covering
  labelled statuses, scenarios, financial line items, diagnostics, material
  intervals, assumptions, controls, and review items while retaining the full
  workbook archive.
- Added `business_plan_api.pipeline`: company details + one or more MIS files
  + a required 12–36 month horizon now run through the sibling forecasting
  model and are automatically ingested into a separate Business Plan API run.
