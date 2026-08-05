# Prediction Model Implementation Plan

> Implementation status: **Complete and verified.** The acceptance evidence for
> every gate is recorded in [formal_check.md](formal_check.md).

## Objective

Build a modular monthly financial forecasting engine in `model/` that consumes
the authoritative output of the existing sibling `parser/`. The model must
forecast only independent business inputs and reconstruct every calculated P&L
row through the parser-preserved accounting formulas.

## System boundary

```text
parser/mis_to_json.py
        ↓ finance-ready parser JSON + workbookMap lineage
model/financial_forecasting
        ↓ merge → graph → profile → forecast → reconstruct → validate
model outputs
        ↓ forecast.json + forecast.xlsx
```

The model does not implement a second XLSX parser. `ParserAdapter` accepts:

- an `.xlsx` workbook and invokes `../parser/mis_to_json.py`; or
- a parser-generated `.json` file directly.

## Required invariants

1. Entity histories never mix.
2. Annual-total columns never become monthly observations.
3. Actuals outrank budgets and forecasts when months overlap.
4. Conflicting actuals are flagged and retained in diagnostics.
5. Blank, explicit zero, calculated, formula-blank, and unresolved statuses
   remain distinguishable.
6. Only reported inputs are forecast directly.
7. Formula-derived amounts and percentages are reconstructed in DAG order.
8. Formula cycles stop the run.
9. Forecast periods are monthly, unique, ordered, and contiguous.
10. Every clipping or constraint correction is logged.
11. JSON and Excel exports reconcile to the same forecast payload.
12. Accounting reconciliation status never claims demonstrated predictive
    accuracy.
13. Blank history can be numerically assumed zero only with an explicit status,
    low confidence, warning, and management-action note.
14. Populated unresolved rows remain visible and are excluded from financial
    formulas until classified.
15. The raw statistical extrapolation is an explicit aggressive case when
    short-history growth exceeds management guardrails.
16. Source currency and primary unit must be established and must match every
    canonical amount observation before modeling begins.
17. Synthetic monthly allocations derived from annual reports are ineligible
    for monthly profiling, backtesting, forecasting, intervals, and export.
18. Complete next-12-month and full-horizon totals are independent of fiscal-
    year presentation buckets.
19. Scenario ordering is evaluated on complete next-12-month totals.
20. Workbook fiscal-year comparisons contain only complete 12-month fiscal
    periods; partial start/end buckets remain auditable JSON data and cannot
    be presented as comparable annual results.
21. Fiscal-year labels use each entity’s source-declared fiscal calendar, not
    a global month-boundary assumption.
22. Default long-horizon forecasts must originate from eligible candidate
    models and rolling-origin evidence; no hard-coded post-year growth rate may
    replace the model-selected path. A user-provided growth assumption is the
    only explicit override.

## Package structure

```text
financial_forecasting/
├── schemas.py
├── parser_adapter.py
├── history.py
├── graph.py
├── classification.py
├── features.py
├── models/
├── backtesting.py
├── ensemble.py
├── reconstruction.py
├── constraints.py
├── plausibility.py
├── engine.py
├── reporting.py
└── cli.py
tests/
├── common.py
├── test_parser_adapter.py
├── test_history.py
├── test_graph.py
├── test_classification.py
├── test_features.py
├── test_models.py
├── test_backtesting.py
├── test_reconstruction.py
├── test_plausibility.py
├── test_source_semantics.py
└── test_engine_reporting.py
```

## Stepwise implementation and acceptance gates

### Step 1 — Typed schemas and parser adapter

- Define canonical observations, row roles, series classes, metrics, forecasts,
  diagnostics, adjustments, and checks.
- Integrate with the existing parser for XLSX and parser JSON inputs.
- Convert parser output into monthly canonical observations with source lineage.
- Gate: blank/populated parser fixtures, status preservation, period exclusion,
  formula lineage, and serialization tests pass.

### Step 2 — Historical merging and validation

- Merge multiple parser outputs chronologically per entity.
- Normalize units, resolve overlaps by reporting basis, flag conflicting
  actuals, and detect missing months.
- Gate: overlap, conflict, missing-month, unit, and entity-isolation tests pass.

### Step 3 — Dependency graph and classification

- Parse row references from monthly formulas.
- Build a DAG, reject cycles, and topologically order reconstruction.
- Classify row roles and direct inputs by business behavior.
- Gate: dependency, cycle, duplicate-label, formula-role, and classification
  tests pass.

### Step 4 — Profiling and features

- Generate lag, rolling, growth, trend, calendar, financial-driver, and
  data-quality features without future leakage.
- Gate: deterministic feature and insufficient-history tests pass.

### Step 5 — Forecast model families

- Implement last value, historical mean, moving average, linear trend, Holt,
  damped Holt, additive ETS, seasonal naïve, ratio-to-Sales,
  Sales-regression, and occurrence-severity candidates.
- Apply history-aware and class-aware eligibility.
- Gate: interface, support, deterministic forecast, and edge-case tests pass.

### Step 6 — Rolling backtesting and adaptive ensemble

- Implement rolling-origin folds and MAE, RMSE, WAPE, MASE, and bias.
- Produce horizon-band weights for months 1–3, 4–12, and 13–24 with a baseline
  floor.
- Gate: split integrity, metric fixtures, normalized weights, and baseline-floor
  tests pass.

### Step 7 — Forecast orchestration and reconstruction

- Forecast Sales first, then other revenue, variable, semi-variable, fixed,
  intermittent, and event-driven inputs.
- Reconstruct totals, margins, EBITDA, PBT, percentages, and memorandum rows.
- Produce 80%/95% widening intervals and base/conservative/aggressive cases.
- Preserve raw extrapolation as aggressive by default; calibrate base and
  conservative Sales paths with annual/monthly growth caps, cost-ratio floors,
  fixed-cost growth floors, and Gross Margin expansion caps.
- Preserve populated unresolved rows and expose blank rows as explicit
  low-confidence assumptions.
- Gate: exact EBITDA/PBT/formula/percentage/memo ties, scenario ordering,
  guardrail, unresolved-row, blank-status, and interval tests pass.

### Step 8 — Constraints and reconciliation

- Enforce configurable non-negativity and ratio bounds.
- Validate formula ties, annual totals, percentages, crore conversion, and
  contiguous horizons.
- Gate: every adjustment is logged and every reconciliation fixture passes.

### Step 9 — Reporting and CLI

- Export complete diagnostics to JSON and a readable Excel workbook.
- Separate accounting checks, predictive evidence, and business plausibility.
- Export Summary, Forecast, Scenarios, Diagnostics, Intervals, Assumptions, and
  Checks sheets.
- Provide a CLI for one or more XLSX/parser-JSON inputs and 12/24/custom
  horizons.
- Gate: JSON round-trip, XLSX signature/content, and CLI tests pass.

### Step 10 — Final formal verification

- Run compilation, all unit/integration tests, deterministic end-to-end runs on
  `parser/template/MIS.xlsx` and `parser/input/MIS_Filled_Sample.xlsx`, and a finance
  reconciliation audit.
- Record commands and actual evidence in `formal_check.md`.
- Record all implementation changes in `changelog.md`.

### Step 11 — Evidence-weighted growth calibration and management inputs

- Anchor Sales scenarios to trailing-six, trailing-three, and exit run-rates.
- Weight raw model uplift by both observed-history depth and naïve-relative
  backtest skill; retain caps as ceilings rather than targets.
- Apply model-specific minimum backtest windows and report fold/test coverage.
- Separate trend and acceleration from level/variance structural breaks.
- Report first-12-month pre/post-guardrail totals for every direct line item.
- Accept repeatable manual annual assumptions for otherwise blank costs.
- Add an auditable Growth Design worksheet and update all review sheets.
- Gate: calibration identities, fold limits, break separation, assumption flow
  through PBT, workbook structure, formula scan, and visual QA all pass.

### Step 12 — Source semantics and complete-horizon controls

- Detect currency, primary unit, source frequency, and observation type from
  parser metadata and source notes.
- Tag annual-total proportional allocations as `synthetic_allocated` and zeros
  without separate disclosure as `not_separately_disclosed`.
- Reject ineligible synthetic monthly histories before any statistical model,
  backtest, interval, or forecast artifact is produced.
- Calculate formula-reconstructed next-12-month and full-horizon summaries for
  every scenario, independently of fiscal-year buckets.
- Validate every key amount and margin across all scenarios, verify source-unit
  agreement, and evaluate scenario ordering on complete next-12-month Sales.
- Put complete-horizon blocks first in Summary, Forecast, and Scenarios sheets.
- Gate: retailer rejection, unit mismatch, absent-disclosure, cross-fiscal
  aggregation, exported-workbook, and artifact-free CLI-failure tests pass.

### Step 13 — Mixed-quality operational-source routing

- Detect explicit non-currency operational units from the source note.
- Detect the documented pattern of genuine monthly Sales combined with synthetic
  reconciled P&L estimates.
- Retain only the source-declared genuine Sales history in a `sales_only`
  forecast scope; exclude costs, margins, EBITDA, and PBT rather than inventing
  a complete P&L.
- Surface the unit, scope, limitation, and excluded-source rationale in JSON
  and every relevant workbook sheet.
- Gate: a three-file 36-month Corporación fixture forecasts Sales only, passes
  control checks, and contains no formula errors or synthetic P&L rows.

### Step 14 — Long-horizon fiscal-period presentation controls

- Retain every monthly forecast and every partial fiscal-period roll-up in
  JSON for traceability.
- Exclude fiscal groups with fewer than 12 forecast months from the Forecast
  sheet’s annual columns and the Scenarios sheet’s comparison blocks.
- State the complete-year-only convention in both sheets so the displayed
  fiscal values are not confused with partial start/end buckets.
- Gate: a 30-month Rossmann forecast from January 2014 through June 2016
  displays complete FY14/FY15 values and retains the partial FY16 value only
  in JSON audit data.

### Step 15 — Source-specific fiscal-calendar controls

- Infer the fiscal-year start month only where a source’s declared FY and
  monthly source dates establish an unambiguous calendar; otherwise retain the
  documented Apr–Mar default.
- Propagate the selected calendar to fiscal summaries, reconciliation checks,
  Forecast columns, Scenarios blocks, JSON metadata, and Summary-sheet notes.
- Reject a multi-source entity whose source fiscal calendars conflict.
- Gate: calendar-year and Apr–Mar fixtures preserve their respective FY labels;
  Rossmann FY13 actual data maps January–December 2014 to FY14.

### Step 16 — Model-selected long-horizon Sales trajectories

- Run Sales through the same eligible candidate set, rolling-origin backtests,
  and horizon-specific adaptive ensemble used by the original pipeline.
- Keep annual seasonal candidates ineligible until two observed annual cycles
  exist; do not replace missing seasonal evidence with a fixed growth rate.
- Apply only visible safety caps to the model path. A growth rate can override
  the pipeline only when the caller explicitly supplies `--sales-growth`.
- Gate: one- and two-cycle Rossmann forecasts report `selectedMethod: ensemble`,
  contain positive candidate weights, contain no long-horizon growth prior, and
  preserve accounting checks and fiscal-year labelling.

### Step 17 — Short-history annual-evidence calibration

- Separate final seasonal eligibility from the leakage-safe one-cycle-to-next-
  cycle seasonal-naive backtest, so a 24-month final forecast can be scored
  against its actual second year without allowing seasonal models for a
  12-month final history.
- For one and two completed annual cycles, anchor the annual base target to the
  complete trailing 12-month total. Do not annualize the final month or let
  short-horizon WAPE prescribe a multi-year growth rate.
- Increase annual model influence only after independent year-over-year
  evidence: zero at one cycle, half at two, full at three or more.
- Gate: Rossmann 2013→2014 annual holdout is below 2% error, 2013+2014 uses a
  seasonal-naive holdout component, and 12/24/36-month forecasts reconcile.

### Step 18 — Evidence-gated growth-led base case

- Permit the base case to grow from 12 months onward only when a trend model
  beats stable baselines on months 4–12 and the series profiler confirms a
  strong trend.
- Calculate growth influence from relative trend WAPE skill, test coverage,
  and history depth, capped at 50%; retain zero growth weight when the evidence
  gate fails.
- Gate: a rising fixture receives a positive learned trend-growth weight that
  increases when history grows from 12 to 24 months, while Rossmann continues
  to reject unsupported trend growth.

### Step 19 — Seasonal-profile monthly allocation

- Separate annual-total forecasting from the distribution of that annual total
  across months. When a complete historical year exists, allocate the annual
  target using the latest observed month shares.
- Do not force a calibrated annual total through a geometric curve beginning at
  a possibly seasonal final month. Reserve that fallback for histories without
  a complete annual profile.
- Gate: Rossmann FY15/FY16 preserve FY14’s monthly profile while their annual
  totals remain independently forecast and all accounting checks reconcile.

### Step 20 — Default one-cycle growth-led case

- Make the model-led Base case the default when exactly one genuine annual
  cycle is available. Blend only 25% of the raw, backtested ensemble target
  into the trailing-year anchor; do not introduce a fixed rate.
- Retain `--evidence-first` for the level-led baseline. A `--sales-growth`
  management assumption takes priority over either automated mode.
- Gate: 12-month history grows above its trailing-year total but stays below
  the raw aggressive case; a 24-month run remains seasonally allocated,
  increasing, reconciled, and fully disclosed in JSON and Excel.

### Step 21 — Fiscal-calendar transition handling

- Permit compatible source files to have a documented fiscal-calendar
  transition when their currency, units, and forecast scope match.
- Record all source calendars and use the most recent source's fiscal calendar
  for forecast presentation; continue to reject any currency, unit, or scope
  mismatch.
- Gate: the 1C FY13/FY14 (Jan–Dec) plus FY15 (Nov–Oct) sequence merges and
  forecasts successfully with the Nov–Oct calendar recorded in output.

## Definition of done

- Every required pipeline stage is implemented behind a typed interface.
- The core runtime uses only Python 3.9+ standard-library modules.
- All automated checks pass from the project root.
- Output includes input profile, source semantics, data quality, graph,
  classifications, selected models, backtests, intervals, scenarios, complete-
  horizon and fiscal summaries, reconciliation, warnings, assumptions, and
  source lineage.
