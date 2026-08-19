# Changelog

## [Unreleased]

### Fixed

- Replaced the single oversized Gemini request with bounded source-evidence
  requests followed by a final synthesis request. Complete parser exports are
  retained across chunks rather than dropping workbook-coordinate data.
- Coalesced small parser fields into a small number of source-evidence
  requests and return Gemini free-tier rate limits to the browser as HTTP 429
  with a retry instruction, instead of an unhelpful HTTP 422 response.
- Kept the Gemini key server-side and require a per-generation confirmation
  before parsed workbook content, uploaded actuals, forecast output, and
  company-context data is sent to Gemini. The original Excel binary is never
  sent, but the complete parser export is sent after confirmation.
- Routed browser API calls through the dashboard's same-origin `/api` proxy.
  A public dashboard tunnel now reaches the local processor without asking a
  visitor's browser to connect to its own `127.0.0.1:8090`.
- Allowlisted ngrok's generated hostname suffix in the development server
  instead of accepting arbitrary Host headers, so a restarted temporary tunnel
  continues to reach the dashboard.
- Removed unused starter icons, unused D1 database examples, and an empty
  framework configuration file from the website project.
- Removed unused bundled-font configuration so the dashboard uses its declared
  system font stack and does not generate font-cache files in the project.
- Cleared disposable local build, preview-cache, and obsolete hosting-cache
  artifacts; they were moved to the macOS Trash rather than permanently erased.
- Removed empty starter folders (`.openai`, `build`, `db`, `drizzle`,
  `examples`, `worker`, and `app/_sites-preview`) after confirming they have no
  runtime, build, test, or documentation references.
- Removed unused ChatGPT authentication and external-hosting/database scaffold
  files. The dashboard now builds with its standard local web runtime only.
- Replaced the single-year-only decision view with a Base-case financial-year
  table that displays every fiscal year represented by the selected horizon.
- Restricted forecast choices to the supported one-, two-, and three-year
  options: 12, 24, and 36 months.
- Removed the large in-browser output-workbook grid from the completed view;
  full detail remains available through the Excel download.
- Removed technical coverage counters from the decision view so it contains
  only forecast measures, scenarios, model status, and review count.
- Prevented optional blank business-plan fields from causing a `.trim()` error
  during forecast submission.
- Configured the dashboard development server to listen on both IPv4 and IPv6
  loopback interfaces, restoring access through `http://127.0.0.1:3000`.
- Kept the forecast action clickable before all required inputs are complete;
  it now reports the missing workbook or company name inline instead of looking
  unresponsive.
- Allowed the local processing API to support both `localhost:3000` and
  `127.0.0.1:3000` dashboard addresses while keeping its CORS allowlist local.
- Automatically scroll to the completed forecast report after its workbook has
  loaded, so users do not need to find the result beneath the optional intake
  fields.

### Added

- Uploaded-actuals review for Sales, Gross Margin, CM1, CM2, CM3, EBITDA, and
  PBT: local percentage/percentage-point movement, source-period provenance,
  revenue bars, and multi-margin trend lines. It no longer uses forecast data
  for these review graphs.
- Optional Gemini 3 Flash AI Business Plan now receives every submitted
  company field, the actual-data review, all local forecast insights, and the
  complete parser export for every uploaded workbook. It returns a schema-
  checked, explicitly labelled three-year AI financial scenario forecast with
  revenue, growth, gross margin, EBITDA margin, unit, rationale and confidence.
- Focused service tests for data-review arithmetic and the structured Gemini
  boundary, executed from CI without an external API call.
- Documented safe, temporary public sharing: expose port 3000 only, keep port
  8090 private, and stop the tunnel after the demo.
- Added `FORECAST_METHODOLOGY.md`, documenting data requirements, candidate
  models, backtesting, scenario logic, guardrails, reconciliations, and limits.
- Forecast Studio dashboard with template download, multi-workbook MIS upload,
  editable worksheet grids, business-plan intake, 12–36 month horizon control,
  output Excel download, and readable forecast insights.
- Local standard-library processing API that patches a copied workbook, calls
  the existing model and Business Plan API pipeline, and returns the output
  workbook and its insight/coverage data to the dashboard.
- Local-only data storage under Git-ignored `data/` and output run manifests.

### Changed

- Gemini transmission now reports whether complete workbook coordinate maps
  were sent. For an unusually large request, only that coordinate-map layer is
  omitted; all parsed financial statements, actual review, forecasts and form
  fields remain included.
- Replaced the fourteen raw JSON-entry boxes with guided, labelled business-plan
  forms using ordinary text, date, number, dropdown, and list inputs.
- Restyled all dropdown controls with clear labels, helper text, improved focus
  states, and a consistent visual selector treatment.
- Added an explicit post-run horizon confirmation so users can see that a
  24-month request produced a complete 24-month output.
