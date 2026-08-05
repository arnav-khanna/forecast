# Formal Check

## Scope

Verification of the local Forecast Studio dashboard and its connection to the
existing parser, forecasting engine, and Business Plan API pipeline.

## Assertions and evidence

- The dashboard exposes a direct download route for the maintained MIS sample
  template and accepts repeated `.xlsx` uploads.
- Uploaded workbooks are extracted into sheet grids. The browser sends only
  explicit cell edits; the server applies them to a copy, preserving the
  original upload and untouched workbook entries.
- Company name and a selected horizon are required before forecasting. The
  dashboard presents only 12-, 24-, and 36-month choices; company metadata and
  every optional Business Plan API section can be supplied.
- Submission runs `business_plan_api.pipeline`, which invokes the existing
  parser-integrated model and ingests its returned forecast workbook.
- Result responses contain a downloadable workbook route, all eight output
  worksheets, human-readable `forecast_insights`, and cell coverage counts.

## Verification result

- `python3 -m py_compile dashboard_server.py`: passed.
- A workbook patch test changed `P&L (Detailed)!C5` in a copied XLSX and the
  extractor returned `12345.6` from the edited copy.
- A real three-file run with `1C_FY13.xlsx`, `1C_FY14.xlsx`, and
  `1C_FY15.xlsx` completed at 12 months. It returned all eight forecast sheets,
  ten readable insight groups, a working Excel download, and 9,712 source cells
  sent with zero omissions.
- `npm run build`: passed.
- `npm test`: passed; the rendered application includes the Forecast Studio
  title, MIS template control, and business-plan intake rather than starter UI.
- The business-plan input surface uses no user-facing JSON fields. Normal form
  values are translated to the nested intake contract before pipeline submission.
- A verified 24-month run contains 24 consecutive forecast headers from
  `2026-04` through `2028-03`; the dashboard now displays the returned horizon
  prominently in the completed-run view.
- The forecast action is disabled only during active processing. Its existing
  guard reports which required input is missing when clicked, and the local API
  explicitly allows both supported dashboard origins.
- `curl` checks against `/api/health` confirmed that requests from
  `http://localhost:3000` and `http://127.0.0.1:3000` each receive their own
  matching `Access-Control-Allow-Origin` header; an `https://example.com`
  origin receives no allow-origin header.
- `python3 -m py_compile dashboard_server.py` and `npm test` both passed after
  the forecast-action and CORS changes.
- The frontend development command explicitly binds to all local interfaces,
  so both documented loopback URLs are reachable from the same machine.
- A direct 24-month API verification with the three `1C` input workbooks
  returned a report workbook with all eight expected sheets, ten insight
  groups, and four coverage metrics. The dashboard scrolls the completed report
  into view after that workbook is received.
- Optional intake values are filtered only after a type check. An undefined,
  null, or blank optional field cannot invoke string methods during submission.
- The completed view derives the Base-case financial-year table from the
  labelled `fiscal_year_totals` returned for Sales, Total Sales, Gross Margin,
  EBITDA, and PBT. It displays every available fiscal-year column rather than
  rendering only the first twelve-month scenario cards.
- The UI restricts the horizon selector to 12, 24, and 36 months. It no longer
  requests or renders the large workbook-view payload after a successful run;
  the unchanged download route provides the complete workbook instead.
- Runtime-dependency audit: the unused ChatGPT authentication helper and
  external-hosting/database scaffold were removed. The frontend has no OpenAI
  or ChatGPT imports, authentication routes, credentials, or network calls;
  its only processing endpoint is the loopback `dashboard_server.py` service.
- File-cleanup audit: the public assets retained are only the referenced
  `favicon.svg` and `og.png`; unused starter icons, database examples, and an
  empty configuration file were removed. Core application, API, documentation,
  test, lint, type, and styling files remain.
- Generated `dist`, `.vinext`, and obsolete `.wrangler` folders were confirmed
  as ignored disposable artifacts and moved to the macOS Trash. The dashboard
  and its local API were then restarted successfully.
- Folder audit: `app`, `public`, and `tests` are application folders;
  `node_modules` is the installed dependency folder; `.git` is repository
  metadata; and `data` is the local, Git-ignored runtime-output folder. Empty
  legacy starter folders were removed.
