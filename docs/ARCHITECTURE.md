# Architecture

## Overview

Forecast Studio is intentionally organised as four explicit local components.
Each component has a narrow responsibility and a documented hand-off, so the
financial output remains inspectable from source workbook to final report.

```text
MIS XLSX workbooks
       │
       ▼
Parser ──► Canonical finance JSON and source lineage
       │
       ▼
Forecasting engine ──► Monthly scenarios, fiscal-year summaries, checks, XLSX/JSON
       │
       ├────────────────────► Business Plan API ──► Readable intake record
       │
       └────────────────────► Local dashboard ────► Key decision view + XLSX download
```

## Component boundaries

### Parser

`parser/mis_to_json.py` reads the maintained workbook layout and maps labelled
rows, periods, values, formulas, units, source metadata, and workbook lineage.
It does not forecast values or infer an accounting policy from unlabelled cells.

### Forecasting engine

`model/financial_forecasting` merges historical observations by entity,
classifies line items, selects history-eligible forecast candidates with
rolling-origin tests, applies scenario guardrails, and reconstructs
formula-derived rows. It emits monthly periods, fiscal-year summaries,
diagnostics, intervals, assumptions, adjustments, and reconciliation checks.

### Business Plan API

`outline/business_plan_api` receives a forecast workbook plus optional business
context. It extracts explicitly labelled forecast tables into a typed,
human-readable record and records cell-level coverage. It does not replace the
forecast model or alter calculated values.

### Dashboard

`website/` is a local browser interface. The React page sends `.xlsx` uploads
and explicit cell edits to `dashboard_server.py` on loopback. The server runs
the local ingestion pipeline and returns decision-ready financial-year totals,
scenario cards, and an Excel download.

## Data lifecycle

1. A user selects one or more historical MIS workbooks.
2. The parser validates the standard structure and source metadata.
3. The engine rejects synthetic monthly allocations and incompatible source
   metadata before modelling.
4. Direct input rows are forecast; calculated rows are reconstructed from the
   dependency graph.
5. The engine produces Base, Conservative, and Aggressive scenarios, applies
   controls, and reconciles formulas and fiscal-year totals.
6. The API maps labelled output into a readable business-plan record.
7. The dashboard shows key measures and offers the complete workbook for review.

## Storage and network boundaries

- The command-line tools process local files.
- The dashboard uses `website/data/` for local uploads, prepared copies, and
  run outputs; it is Git-ignored.
- The dashboard calls `dashboard_server.py` on the same machine for its local
  forecast and data-review workflow.
- The project contains no runtime ChatGPT, OpenAI API, telemetry, or remote
  upload dependency for forecasts. The optional Gemini Business Plan feature
  sends only a compact review and user-entered business context after explicit
  confirmation; it never uploads the Excel workbook or exposes its API key to
  the browser.

## Trust model and limitations

The system preserves lineage, source-unit checks, formula reconstruction, and
model diagnostics. These controls make a forecast auditable, but they do not
make it certain. Incomplete history, structural breaks, missing inputs, and
changes in business operations must be reviewed before using output for an
operating, financing, or investment decision.
