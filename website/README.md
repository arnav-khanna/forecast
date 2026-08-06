# Forecast Studio

Forecast Studio is a local dashboard for the full workflow already implemented
in this repository:

`MIS workbook(s) → parser + forecasting model → Excel review pack → readable Business Plan API record`

It runs locally by default because it invokes the sibling Python forecasting
model against your financial workbooks. Uploaded files remain under
`website/data/`, which is ignored by Git.

## What it does

- Downloads the existing `MIS_Filled_Sample.xlsx` template.
- Uploads one or more annual MIS `.xlsx` workbooks.
- Displays each workbook and worksheet as an editable grid. Changes are applied
  to a copied workbook for the current run, preserving the uploaded original.
- Collects company identity, a 12-, 24-, or 36-month horizon, notes, and optional
  guided form fields for every one of the fourteen Business Plan API sections.
- Runs the existing `financial_forecasting` model and automatically ingests the
  output through the Business Plan API pipeline.
- Shows output workbook tabs plus a human-readable scenario, diagnostics,
  assumptions, confidence-interval, control, and coverage view.
- Downloads the returned eight-sheet Excel forecast review pack.

## Run locally

Requirements: Python 3.9+ and Node.js 22.13+.

### Standalone runtime

The dashboard does not call ChatGPT, the OpenAI API, or any generative-AI
service. It has no ChatGPT login or OpenAI API key. By default, the browser
talks only to the local `dashboard_server.py` service, which calls the
project's local parser, model, and Business Plan API packages.

In one terminal, start the local processor:

```bash
cd /Users/rajivkhanna/Downloads/prediction_model/website
python3 dashboard_server.py
```

In a second terminal, start the dashboard:

```bash
cd /Users/rajivkhanna/Downloads/prediction_model/website
npm run dev
```

Open `http://localhost:3000` or `http://127.0.0.1:3000`; both standard local
addresses are supported.

If the dashboard was already running when you pulled an update, stop it and
run `npm run dev` again once so it picks up the local-address setting.

## Temporary public sharing

For a time-limited demo, expose only the dashboard port after both local
services are running:

```bash
cd /Users/rajivkhanna/Downloads/prediction_model/website
ngrok http 3000
```

Share the HTTPS address printed by ngrok. The Vite server proxies same-origin
`/api` requests to the private `127.0.0.1:8090` processor, so visitors need
only the one dashboard URL and cannot directly address the processor port.
An ngrok URL is public: anyone with it can upload workbooks and start forecast
runs on this Mac. Never use it with confidential MIS data, and stop the ngrok
process when the demo is finished. The VS Code remote tunnel can remain active
for remote development; it is not needed for people to use the dashboard URL.

## Data entry

Company name and the forecast horizon are required. The available horizons are
12, 24, and 36 months. Company ID, industry,
headquarters, website, notes, and all fourteen business-plan sections are
optional. Each section uses standard text, date, number, dropdown, and
one-item-per-line fields; the dashboard translates those inputs into the nested
Business Plan API contract automatically.

You may leave every optional business-plan field empty. Blank optional values
are excluded from the submitted business-plan record.

The results panel confirms the exact requested horizon after the forecast is
created. For example, a 24-month request produces 24 consecutive monthly
periods in the output workbook, not a 12-month forecast repeated twice.

The **Create forecast** button stays clickable until processing begins. If a
workbook or company name is missing, it reports that exact prerequisite below
the action rather than appearing inactive.

After a successful run, the page automatically moves to the completed report.
There you can review key Base-case measures by every financial year included in
your horizon and the first-year scenario range. The detailed workbook is not
rendered in the browser; use **Download output Excel** for monthly line items,
assumptions, diagnostics, intervals, and checks.

## Forecast methodology

See [FORECAST_METHODOLOGY.md](FORECAST_METHODOLOGY.md) for the source-data
requirements, model candidates, backtesting, scenario calibration, guardrails,
accounting reconstruction, and limitations behind the displayed figures.

## Outputs

Each run creates an isolated folder under `website/data/runs/` containing the
forecast XLSX, forecast JSON, local Business Plan API record, coverage report,
and run manifest. The dashboard exposes the returned XLSX as a download and
renders a concise, decision-ready summary of the readable forecast insights.
Technical ingestion coverage is retained in the run folder and workbook, rather
than shown in the decision view.

## Development and verification

```bash
python3 -m py_compile dashboard_server.py
npm run build
npm test
```

The Python processing service uses only the standard library and the existing
`outline`/`model` packages. It accepts only `.xlsx` uploads, validates file and
cell edit requests, and keeps all local state Git-ignored.

## Community and support

Repository-wide architecture and development guidance lives in
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) and
[docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md). Before contributing, read
[CONTRIBUTING.md](../CONTRIBUTING.md), [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md),
and [SECURITY.md](../SECURITY.md). Use [SUPPORT.md](../SUPPORT.md) for help and
never share confidential MIS files, credentials, or personal data publicly.

This dashboard is subject to the repository's proprietary
[non-commercial, no-modifications licence](../LICENSE). Commercial use,
redistribution, hosting, and code changes require Arnav Khanna's prior written
permission.
