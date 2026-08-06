# Formal Check

This document records the verification evidence for the parser-integrated
financial forecasting engine. “Verified” means the implementation satisfied its
stated invariants under deterministic static, unit, integration, finance, and
spreadsheet checks. It does not claim theorem-prover certification.

## Verification environment

- Python: 3.9.6
- Runtime dependencies: Python standard library only
- Parser boundary: `../parser/mis_to_json.py`
- Blank fixture: `../parser/template/MIS.xlsx`
- Populated fixture: `../parser/input/MIS_Filled_Sample.xlsx`
- Parser JSON fixture: `../parser/output/output.json`
- Implementation: 25 package modules plus the entry point, 2,774 package lines
- Automated tests: 75 (3 conditional fixture tests skipped when their source files are absent)

## Step 1 — Schemas and parser adapter

**Status: Verified**

Assertions:

- XLSX input is passed to the existing parser rather than reparsed in `model/`.
- Parser JSON can be consumed directly.
- Annual-total columns do not become monthly observations.
- Source file, sheet, cell, row, formula, unit, basis, and value status survive.
- Blank, explicit-zero, calculated, and unresolved states remain distinct.

Evidence:

- `tests/test_parser_adapter.py`: 7 passing tests.
- Populated fixture produced 456 observations = 38 line items × 12 months.
- Blank fixture preserved blank, explicit-zero, and formula-calculated states.
- Direct XLSX integration produced 456 lineage records through the existing
  parser boundary.

## Step 2 — Historical merging and validation

**Status: Verified**

Assertions:

- Merge key is `(entity, period, line_item)`.
- Actual outranks budget, which outranks forecast.
- Conflicting actual values create diagnostics.
- Different entities stay separate.
- Missing months and duplicate keys are detected.

Evidence:

- `tests/test_history.py`: 5 passing tests.
- Overlap, conflict, entity-isolation, missing-month, and unique-key fixtures all
  passed.

## Step 3 — Dependency graph and classification

**Status: Verified**

Assertions:

- Formula row references map to stable line-item IDs.
- Dependencies precede their consumers.
- Cycles stop execution.
- Percentage and memorandum nodes remain derived.
- Direct inputs receive configurable financial-behavior classes.

Evidence:

- `tests/test_graph.py`: 6 passing tests.
- `tests/test_classification.py`: 2 passing tests.
- `Total Sales` depends on the four expected revenue inputs.
- Deliberate two-node cycle raised `ValueError`.
- Formula evaluator reconciled arithmetic and `IFERROR` percentage formulas.
- A zero-valued Rate Difference row remains revenue; a sparse cost series is
  classified as intermittent.

## Step 4 — Profiling and features

**Status: Verified**

Assertions:

- Lag and rolling features use prior data only.
- Calendar and fiscal-year features are deterministic.
- Driver ratios do not divide by zero.
- History, missingness, zeroes, outliers, cycles, trend, volatility, and breaks
  are profiled.

Evidence:

- `tests/test_features.py`: 3 passing tests.
- Lag-1 and rolling-mean fixtures confirmed no current/future leakage.

## Step 5 — Model families and eligibility

**Status: Verified**

Assertions:

- Every model implements `supports`, `fit`, `predict`, and `diagnostics`.
- Baselines, trend, seasonal, driver, and intermittent families are present.
- Annual seasonality requires at least 24 observed months.
- Forecast horizon must be positive and fitting is required before prediction.

Evidence:

- `tests/test_models.py`: 8 passing tests.
- Deterministic fixtures verified baseline, linear, damped, seasonal, ratio,
  regression, and occurrence-severity behavior.

## Step 6 — Backtesting and adaptive ensemble

**Status: Verified**

Assertions:

- Rolling origins never train on future values.
- MAE, RMSE, WAPE, MASE, and bias are calculated.
- Weights sum to 1 in all three horizon bands.
- Baselines retain at least the configured minimum aggregate weight.

Evidence:

- `tests/test_backtesting.py`: 4 passing tests.
- Metric fixture, multiple-fold fixture, weight normalization, baseline floor,
  and band combination passed.

## Step 7 — Forecasting and financial reconstruction

**Status: Verified**

Assertions:

- Sales is forecast before Sales-driven costs.
- Only reported inputs are modeled directly.
- Totals, margins, CM1/CM2/CM3, EBITDA, PBT, percentages, and memorandum values
  are reconstructed in DAG order.
- Annual percentages derive from annual amount relationships.
- Confidence intervals widen with horizon.
- Base, conservative, and aggressive scenarios are produced.
- The raw short-history extrapolation is not silently treated as neutral base.
- Blank histories and populated unresolved rows have explicit forecast status.

Evidence:

- `tests/test_reconstruction.py`: 5 passing tests.
- `tests/test_engine_reporting.py`: 8 passing tests.
- `tests/test_plausibility.py`: 13 passing tests.
- 12-month populated run passed 275 checks.
- 24-month populated run passed 499 checks and produced FY27/FY28 summaries.
- Exact EBITDA/PBT, Gross Margin %, and crore memorandum fixtures passed.
- Real-fixture FY27 Sales Gross reconciled to ₹724.00 lakh conservative,
  ₹842.38 lakh base, and ₹1,230.35 lakh aggressive.
- Base FY27 Gross Margin expansion was approximately 2.0 percentage points,
  within the 2.5-point policy cap; aggressive expansion was flagged `REVIEW`.
- `unlabelled_row_36` remained 2 per month and 24 per full fiscal year without
  entering any financial formula.

## Step 8 — Constraints and reconciliation

**Status: Verified**

Assertions:

- Ordinary negative revenue/cost inputs are clipped only through explicit
  rules.
- Every change creates an adjustment record.
- Scenario policy corrections identify the scenario, original value, adjusted
  value, period, rule, and reason.
- Forecast periods are contiguous.
- Formula and annual-total checks expose tampering.

Evidence:

- Negative-input fixture clipped to zero and logged the original value, new
  value, rule, period, entity, and line item.
- Deliberately modified EBITDA failed reconciliation at the expected location.
- All unmodified end-to-end checks passed.

## Step 9 — JSON, Excel, and CLI reporting

**Status: Verified**

Assertions:

- JSON round-trips into a valid object.
- XLSX output is a valid Open XML ZIP package.
- Derived Forecast cells contain Excel formulas.
- Checks sheet exposes overall and row-level status.
- Accounting, predictive, and plausibility statuses are separate.
- CLI writes both formats and returns a nonzero code for handled failures.

Evidence:

- JSON/XLSX/CLI integration tests passed.
- Artifact inspection opened eight sheets: `Summary!A1:G20`, `Growth
  Design!A1:G34`, `Forecast!A1:AF41`, `Scenarios!A1:G80`,
  `Diagnostics!A1:R82`, `Intervals!A1:J915`, `Assumptions!A1:D28`, and
  `Checks!A1:I460`.
- Formula-error scan matched 0 `#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, or
  `#N/A` cells.
- Visual inspection covered all eight user-facing sheets and confirmed readable
  titles, status blocks, assumptions, diagnostics, intervals, labels,
  percentages, frozen headers, and check evidence.

## Review-remediation audit

**Status: Verified**

Assertions:

- Reconciliation PASS is explicitly limited to accounting/spreadsheet scope.
- Predictive validation is `not_established` for the 12-month fixture.
- The aggressive growth and margin cases remain visible and are flagged for
  management review rather than deleted.
- Blank cost rows are numerically zero only under a named, low-confidence
  assumption.
- Selected models, training length, backtest periods, folds, MAE/WAPE/MASE,
  naïve comparison, intervals, break warnings, smoothness warnings, scenarios,
  and driver constraints are visible in Excel and JSON.

Evidence:

- `Summary` shows `WORKBOOK CONTROL CHECKS: PASS`, `PREDICTIVE VALIDATION:
  NOT ESTABLISHED`, and `BUSINESS PLAUSIBILITY: REVIEW REQUIRED`.
- `Diagnostics` exposes the Sales best backtest model, 12 history months, an
  eight-month minimum training window, 2025-12 through 2026-03 evidence, six
  folds, ten test observations, selected metrics, and naïve WAPE comparison.
- `Assumptions` identifies all three blank-cost assumptions and the unresolved
  row treatment.
- `Intervals` contains monthly 80%/95% bounds, status, and confidence.

## Step 10 — Final end-to-end audit

**Status: Verified**

Commands executed:

```bash
python3 -m compileall -q financial_forecasting tests main.py
python3 -m unittest discover -s tests -v
python3 -m financial_forecasting ../parser/output/output.json \
  --entity-id company_001 --horizon 24 --output-dir <temporary-directory>
```

Actual results:

```text
Ran 68 tests in 1.005s
OK

12-month XLSX→parser→model run:
  lineage observations: 456
  reconciliation and source/horizon checks: 275
  status: PASS

24-month parser-JSON run:
  forecast periods: 24
  fiscal summaries: FY27, FY28
  reconciliation and source/horizon checks: 499
  model control status: PASS
  predictive validation: NOT ESTABLISHED
  business plausibility: REVIEW REQUIRED
  explicit low-confidence assumptions: 3 blank-history cost rows
  unresolved row 36: 2 per month, 24 per full fiscal year
  FY27 Sales Gross: conservative 724.00; base 842.38; aggressive 1,230.35

Excel audit:
  sheets: 8
  formula errors: 0
  visual pass: PASS
```

Code-quality search found no TODOs, placeholders, or unimplemented concrete
functions. Abstract model methods explicitly raise `NotImplementedError`.

## Step 11 — Growth calibration and business-input audit

**Status: Verified**

Assertions:

- The base target starts from observable run-rate evidence rather than an
  automatic maximum-growth target.
- Model influence equals history-depth weight multiplied by positive
  naïve-relative backtest skill.
- Policy growth rates remain ceilings; later-year ceilings decay from the
  prior calibrated rate.
- The Sales trend and acceleration do not automatically create a structural
  break warning.
- Each direct line exposes first-12-month raw, calibrated, and adjustment
  totals.
- A management annual assumption for a blank cost row enters the monthly P&L
  and flows through formula-reconstructed PBT.

Evidence:

- Trailing-12 actual: ₹459.00 lakh; trailing-six annualized: ₹616.00 lakh;
  trailing-three annualized: ₹724.00 lakh; exit annualized: ₹816.00 lakh.
- Operational anchor identity passed:
  `sqrt(724 × 816) = 768.624746`.
- History weight: `12 / (12 + 48) = 0.20`; backtest skill: `0.798717`;
  final model weight: `0.159743`.
- Evidence target identity passed:
  `768.624746 + 0.159743 × (1,230.351504 − 768.624746) = 842.382525`
  within rounding tolerance.
- Base monthly Sales sum: ₹842.382524 lakh; it is below the ₹918.00 lakh
  first-year ceiling. Base monthly growth is approximately 0.49%, showing that
  annual growth is largely exit-run-rate carryover rather than a 4% monthly
  target.
- Sales diagnostic: Holt-linear best backtest model, eight-month minimum
  training, six folds, ten test observations, horizons 1 and 3, selected WAPE
  5.32% versus naïve WAPE 26.43%.
- Sales profile: strong trend `true`, growth acceleration `true`, level shift
  `false`, variance shift `false`, confirmed break `false`.
- A ₹24.00 lakh annual Interest / Finance Cost assumption produced ₹24.00 lakh
  of FY27 finance cost and an exact ₹24.00 lakh EBITDA-to-PBT difference.
- Direct XLSX integration preserved 456 lineage observations and passed all 275
  12-month accounting, source, and horizon checks.
- The 24-month parser-JSON run passed all 499 accounting, source, and horizon
  checks.
- Workbook inspection found eight expected sheets and zero formula-error
  matches. Visual QA covered both Diagnostics sections as well as every other
  user-facing sheet.

## Step 12 — Source semantics and complete-horizon audit

**Status: Verified**

Assertions:

- Source currency, unit, frequency, and observation type are established before
  any forecast operation.
- USD-million retailer sources are never relabeled as INR lakh/crore.
- Proportional monthly allocations from annual filings cannot enter monthly
  profiling, backtesting, structural-break analysis, intervals, or forecasts.
- Zero-filled lines without separate public disclosure are distinguished from
  reported operating zeroes.
- Next-12-month and full-horizon totals are reconstructed independently from
  fiscal-year presentation buckets for every scenario and key metric.
- Scenario ordering is evaluated on complete next-12-month Sales totals.

Evidence:

- Parser audit identified the Sample as genuine monthly `INR_lakhs` with an
  `INR_crore` memorandum unit. Best Buy, Target, and Walmart were identified as
  synthetic annual-source allocations in `USD_millions`, with no memorandum
  currency conversion.
- Synthetic public-company zero rows were emitted as
  `not_separately_disclosed`; eligible non-formula allocations were emitted as
  `synthetic_allocated`.
- Engine and CLI checks rejected all three retailer inputs with exit code 1 and
  produced zero forecast artifacts.
- A deliberately inconsistent USD-metadata/INR-observation fixture stopped
  before forecasting with a source-unit mismatch.
- A genuine monthly fixture ending in January produced a February–January
  forecast crossing FY25/FY26. Its complete next-12-month Sales exactly equaled
  the sum of both partial fiscal buckets, and Summary/Scenarios displayed the
  complete horizon first.
- Sample next-12-month Sales ordering passed: conservative `724.000001`, base
  `842.382524`, aggressive `1,230.351504` INR lakhs.
- The current Sample run passed 275 accounting, formula, unit, horizon, margin,
  and ordering checks. Workbook inspection found eight sheets and zero matches
  for `#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, or `#N/A`.
- Visual QA covered Summary, Forecast, Scenarios, and Checks. A leading-comma
  amount-format defect found during rendering was corrected and regression-
  tested before final export.
- Current deliverable SHA-256 values:
  - XLSX: `ff5410421a094a1a55a92fdb55e2b413b1ba1996cdedc79eef56ee47b9afa533`
  - JSON: `a197c3e6cca62a5366e862dabdbe41c86d071d9905aeceaf82f2828a13f4227f`

## Step 13 — Mixed-quality operational-source audit

**Status: Verified**

Assertions:

- A source note using `Unit: recorded sales units` is accepted as a validated
  non-currency operational unit rather than failing currency detection or being
  mislabeled as INR/USD.
- When the source note identifies Sales as exact monthly data and other P&L
  rows as synthetic reconciled estimates, only Sales enters the forecast.
- The resulting workbook states `Sales-only scope`, identifies the operational
  unit, and does not display synthetic costs, margins, EBITDA, or PBT as model
  output.

Evidence:

- `Corporacion_2013.xlsx`, `Corporacion_2014.xlsx`, and
  `Corporacion_2015.xlsx` provided 36 consecutive genuine Sales months.
- Parser metadata was `currency: non_currency`,
  `primaryUnit: recorded_sales_units`,
  `historyObservationType: mixed_quality_monthly`, and
  `forecastScope: sales_only`.
- The engine retained 36 Sales lineage observations and excluded the remaining
  35 synthetic reconciled line items from the forecast graph.
- The 12-month run passed all 11 Sales-only controls, with the complete base
  forecast of `296,411,623.638452` recorded sales units.
- Workbook structural inspection found eight sheets and no `#REF!`, `#DIV/0!`,
  `#VALUE!`, `#NAME?`, or `#N/A` errors. Visual QA confirmed the Sales-only
  scope in Summary, Forecast, Scenarios, Diagnostics, Intervals, Assumptions,
  and Checks.
- Corporación deliverable SHA-256 values:
  - XLSX: `0fa61ad3b38d8b6c9ca37d0aaed808fb2a005ad79993a909670d391c2a9831bb`
  - JSON: `cfec3c6e3997e0d5a57a4ec6563d6cf2b7f59289ab66bad35e13eaa49770443f`

## Step 14 — One-cycle forecasting and 12-month presentation audit

**Status: Verified**

Assertions:

- A 12-month horizon is presented as one complete next-12-month decision
  period, not as partial fiscal-year fragments.
- A single annual cycle without a confirmed strong trend uses month-by-month
  seasonal persistence as the base case rather than extrapolating the final
  observed month.
- The one-cycle conservative/base/aggressive cases are explicitly −5%/0%/+5%
  level scenarios, not falsely described as statistical confidence bounds.

Evidence:

- The Rossmann 2013 source total was `1,792,339.970558` INR lakhs. A model
  trained solely on those 12 months forecast `1,792,339.970559` for 2014 in
  the base case; supplied 2014 actual Sales were `1,766,403.988052`, a 1.47%
  variance.
- A previous partial-year interpretation was traced to a hard-coded Apr–Mar
  calendar. Source-specific fiscal-calendar inference now supersedes that
  assumption before any annual labels or workbook columns are generated.
- The 12-month Workbook Summary, Forecast, and Scenarios sheets show only the
  complete `Next 12 Months` total. Formula-error scan returned zero matches.

## Step 15 — Source-specific fiscal-calendar and long-horizon presentation audit

**Status: Verified**

Assertions:

- The fiscal calendar is inferred from a source-declared FY and its monthly
  dates rather than applying an Apr–Mar convention globally.
- A custom horizon retains all monthly forecast values and fiscal roll-ups in
  JSON, including incomplete start/end fiscal periods.
- Forecast and Scenarios workbook comparisons show fiscal years only when they
  contain exactly 12 forecast months.
- A partial fiscal stub cannot be visually compared to a full fiscal year.

Evidence:

- Command: `python3 -m financial_forecasting ../parser/input/Rossmann_2013.xlsx --entity-id Rossmann_2013 --horizon 30 --output-dir <temporary-directory>`.
- Rossmann declares `FY13 Actual` and contains January–December 2013 actuals.
  The inference therefore selected fiscal-year start month `1` (Jan–Dec), with
  evidence `inferred_from_declared_fiscal_period_and_monthly_dates`.
- The 30-month forecast spans `2014-01` through `2016-06`. JSON audit values
  are FY14 `1,792,340.0` (12 months), FY15 `1,792,340.0` (12 months), and
  FY16 `857,997.0` (Jan–Jun, 6 months).
- The exported Forecast and Scenarios sheets display complete FY14/FY15 only,
  alongside the complete next-12-month and full-horizon totals. The Summary,
  Forecast, and Scenarios sheets state the Jan–Dec source fiscal calendar.
- Regressions cover calendar-year fiscal labelling, retained Apr–Mar labelling,
  source metadata, reconciliation, and exported workbook columns.
- Full automated suite: `Ran 74 tests in 1.896s`, `OK (skipped=3)`.

## Step 16 — Fixed-prior long-horizon policy audit

**Status: Superseded by Step 17**

The fixed post-year growth-prior policy recorded in the previous revision was
removed at the requester’s direction. It is retained in this dossier only as
historical audit context and is not part of the current implementation.

## Step 17 — Model-selection pipeline restoration audit

**Status: Verified; quantitative evidence superseded by Step 18**

Assertions:

- Sales enters `_forecast_series` unless the caller explicitly supplies
  `--sales-growth`; no one-cycle or long-horizon branch replaces it with a
  fixed deterministic rate.
- Eligible candidates are evaluated through rolling-origin backtests and
  combined with horizon-specific adaptive-ensemble weights.
- A 12-month history does not unlock annual seasonal candidates, because a
  second observed annual cycle is required for eligibility.
- The base and conservative scenarios retain evidence-weighted run-rate
  calibration and visible caps as guardrails. The raw statistical ensemble
  remains the aggressive scenario.
- Fiscal-year labels and complete-year workbook presentation remain correct.

Evidence:

- Regressions `test_one_cycle_uses_the_candidate_model_ensemble`,
  `test_long_horizon_uses_source_fiscal_calendar_and_excludes_partial_years`,
  and `test_two_cycles_use_a_model_selected_long_horizon_path` assert the
  restored path, fiscal-year controls, positive ensemble evidence, and absence
  of the removed policy field.

## Step 18 — Short-history annual-evidence calibration audit

**Status: Verified**

Assertions:

- A 12–24 month history cannot use the final reported month or short-horizon
  WAPE as proof of a 12–36 month annual growth rate.
- The base annual target therefore anchors to the complete trailing 12-month
  total for fewer than three annual cycles. The annual-cycle model contribution
  is zero at one completed cycle, half-weighted at two, and fully eligible at
  three; Step 19 separately governs evidence-qualified trend growth.
- Seasonal-naive remains unavailable as a final model below 24 months, but a
  leakage-safe fold may train on a completed first year and score its prediction
  against the second year when 24 months are available.
- Scenario ordering, accounting reconstruction, and fiscal-year presentation
  remain intact after the calibration change.

Evidence:

- Rossmann 2013-only → FY14 holdout: FY13 Sales were `1,792,340.0`; the revised
  FY14 base forecast is `1,792,340.0` against supplied FY14 actual
  `1,766,404.0`, an annual-total error of `1.47%`.
- Rossmann 2013+2014, 36-month base forecast: FY15 `1,768,847.1`, FY16
  `1,769,703.3`, FY17 `1,770,003.1`. These values use a 3.92% model weight
  after the two-cycle annual-evidence discount, not an arbitrary fixed growth
  rate.
- `test_seasonal_naive_uses_one_cycle_to_next_cycle_holdout_only_in_backtesting`
  verifies the isolated 12-month seasonal holdout; the Rossmann source-
  semantics test verifies the sub-2% held-out annual result and the two-cycle
  ensemble contains the seasonal component.
- Full automated suite: `Ran 74 tests in 1.996s`, `OK (skipped=3)`.

## Step 19 — Evidence-gated growth-led forecasting audit

**Status: Verified**

Assertions:

- Growth may enter the base case from 12 months onward only if a trend model
  beats stable baselines in the months 4–12 backtest band and the profiler
  confirms a strong trend.
- The trend-growth contribution is learned from relative WAPE skill, test
  coverage, and history depth; it rises with retained evidence and is capped at
  50%, not a hard-coded annual growth percentage.
- Series whose trend candidates underperform stable models retain the
  level-led base path even if an operator expects the business to grow.

Evidence:

- The rising populated fixture selects Holt-linear as its best trend candidate:
  5.32% months-4–12 WAPE versus 44.89% for the best stable baseline. It receives
  a 36.73% learned trend-growth weight at 12 months and produces a growth-led
  base path.
- The same qualified trend evidence has a larger weight at 24 months in
  `test_growth_led_weight_increases_with_history_when_trend_skill_holds`.
- Rossmann’s best trend WAPE is 10.53% versus 7.31% for its best stable
  baseline with 24 months, so its learned trend-growth weight correctly remains
  zero; no unsupported growth is injected.
- Full automated suite: `Ran 75 tests in 1.958s`, `OK (skipped=3)`.

## Step 20 — Seasonal-profile monthly path audit

**Status: Verified**

Assertions:

- A complete historical year supplies the monthly allocation profile for each
  separately forecast annual Sales total.
- The engine does not use a geometric decay from the final actual month when a
  12-month profile exists; month-to-month seasonal movement is retained.
- The profile distribution is tested separately from the annual forecast total,
  preserving both a realistic monthly path and auditable annual reconciliation.

Evidence:

- Rossmann FY14 monthly Sales are used as the base profile. FY15 base begins
  `152,286.0`, `145,125.5`, `156,558.1`, `157,795.1`, and ends `163,939.7`,
  preserving the January–December shape rather than declining every month.
- FY16 repeats the same month shares against its own annual target; its first
  four values are `152,359.7`, `145,195.7`, `156,633.9`, `157,871.5`.
- `test_base_monthly_sales_preserves_latest_annual_profile` and
  `test_two_cycles_use_a_model_selected_long_horizon_path` verify profile
  shares, 12/24-month continuity, and the absence of a monotonic decline.
- Full automated suite after the profile-allocation change: `Ran 75 tests in
  1.913s`, `OK (skipped=3)`.

## Step 21 — Opt-in one-cycle growth-led forecast audit

**Status: Superseded by Step 22**

Assertions:

- `--growth-led` is explicit and cannot be combined with `--sales-growth`; it
  requests a model-led scenario while preserving the evidence-first default.
- With exactly one complete genuine annual cycle and no confirmed structural
  break, the Base annual target equals the trailing-year anchor plus 25% of the
  raw, rolling-origin ensemble delta. It is therefore neither a copied annual
  total nor the unguarded aggressive projection.
- The monthly path uses the complete observed-year profile, so model-led annual
  growth scales every seasonal month consistently rather than producing a
  fabricated monotonic monthly curve.
- The selected mode, 25% one-cycle blend, Base target, raw target, and method
  are visible in JSON and the workbook Growth Design sheet.

Evidence:

- Command: `python3 -m financial_forecasting ../parser/input/Rossmann_2014.xlsx
  --entity-id Rossmann --horizon 24 --growth-led --output-dir outputs`.
- Rossmann FY14 actual Sales were `1,766,404.0`. The growth-led Base produces
  FY15 `1,845,062.7` (+4.45%) and FY16 `1,873,818.9` (+1.56%). Its FY15 raw
  ensemble reference is `2,081,038.8`; the Base is deliberately between the
  history anchor and that aggressive projection.
- FY15 begins `158,847.6`, `151,378.6`, `163,303.8`, `164,594.1` and ends
  `171,003.5`, preserving the FY14 January–December profile while scaling the
  annual total.
- The exported workbook contains eight review sheets. Artifact inspection
  found zero `#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, or `#N/A` entries;
  Growth Design, Forecast, and Checks were rendered and visually reviewed.
- Full automated suite after this change: `Ran 77 tests in 2.188s`,
  `OK (skipped=3)`.

## Step 22 — Default one-cycle growth-led calibration audit

**Status: Verified**

Assertions:

- The ordinary CLI command defaults to growth-led calibration for one complete
  genuine annual cycle. No `--growth-led` flag is required.
- `--evidence-first` explicitly restores the level-led historical baseline.
  A manual `--sales-growth` assumption remains authoritative over automated
  calibration.
- The default 12/24-month output uses the same 25% raw-ensemble blend and
  seasonal-profile allocation verified in Step 21; only the default selection
  changed.

Evidence:

- Command: `python3 -m financial_forecasting ../parser/input/Rossmann_2014.xlsx
  --entity-id Rossmann --horizon 24 --output-dir outputs`.
- Default Base result: FY15 `1,845,062.7` and FY16 `1,873,818.9`; this differs
  from the FY14 actual anchor of `1,766,404.0` and uses method
  `growth_led_one_cycle_ensemble_blend`.
- Control result with `--evidence-first`: FY15 `1,766,404.0`, FY16
  `1,766,404.0`, method `evidence_weighted_run_rate_path`.
- Full automated suite after the default change: `Ran 77 tests in 2.259s`,
  `OK (skipped=3)`.

## Step 23 — Fiscal-calendar transition audit

**Status: Verified**

Assertions:

- Source files for one entity must still match on currency, primary and
  memorandum unit, and forecast scope; those mismatches remain fail-closed.
- A fiscal-calendar change alone no longer rejects otherwise compatible source
  history. Every source calendar is retained in output metadata.
- Forecast fiscal-year labels use the most recent source file's calendar and
  the transition is disclosed to reviewers.

Evidence:

- `1C_FY13.xlsx` and `1C_FY14.xlsx` are INR lakhs / INR crore, full-P&L,
  Jan–Dec sources. `1C_FY15.xlsx` has the same units and scope but is Nov–Oct.
  Their overlapping November and December 2014 Sales actuals agree exactly.
- Command: `python3 -m financial_forecasting ../parser/input/1C_FY13.xlsx
  ../parser/input/1C_FY14.xlsx ../parser/input/1C_FY15.xlsx --entity-id
  1C_2013_2014_2015 --horizon 24 --output-dir outputs` completed successfully.
- Output source metadata records start months `{1, 11}`, sets
  `fiscalYearStartMonth` to `11`, and reports
  `transition_uses_latest_source_fiscal_calendar`. Workbook Summary displays
  the Nov–Oct calendar and the transition note.
- The generated workbook has eight review sheets; its formula-error scan found
  zero `#REF!`, `#DIV/0!`, `#VALUE!`, `#NAME?`, or `#N/A` entries. Summary,
  Growth Design, Forecast, Scenarios, Diagnostics, Intervals, Assumptions, and
  Checks were rendered for visual review.
- Full automated suite: `Ran 78 tests in 3.254s`, `OK (skipped=3)`.

## Step 24 — GitHub community-standard repository audit

**Status: Verified**

Assertions:

- The repository root provides an overview, proprietary licence, contribution
  guidance, Code of Conduct, and security policy suitable for its restricted
  distribution model.
- Pull requests and issues have structured templates that require focused
  validation and prohibit confidential financial data.
- CI compiles and tests `model/` against supported Python 3.9, 3.11, and 3.13
  on pushes and pull requests to `main`; Dependabot tracks GitHub Actions.
- Root ignore and attribute rules treat Excel workbooks as binary and prevent
  accidental source-data publication, except for the deliberate parser template
  fixture.

Evidence:

- YAML syntax validation passed for the CI workflow, Dependabot configuration,
  two issue forms, and issue-template configuration.
- CI regenerates `parser/output/output.json` from the deliberately checked-in,
  non-confidential `parser/input/MIS_Filled_Sample.xlsx` fixture before test
  execution; other XLS/XLSX source material is ignored by default.
- Local CI-equivalent checks passed: parser fixture generation,
  `python3 -m compileall -q financial_forecasting`, and `python3 -m unittest
  discover -s tests -v`.
- Full suite result: `Ran 78 tests in 3.066s`, `OK (skipped=3)`.

## Final verdict

**IMPLEMENTATION, SOURCE-SEMANTICS, AND ACCOUNTING VERIFICATION: PASS.** All
planned stages are implemented, all 78 automated tests pass (with 3
fixture-dependent tests conditionally skipped when the input files are absent), the real parser
boundary is exercised with blank, genuine-monthly, and ineligible synthetic
workbooks, 12- and 24-month forecasts reconcile, and JSON/Excel outputs pass
structural, unit, complete-horizon, formula, and visual checks.

**PREDICTIVE VALIDATION FOR THE CURRENT 12-MONTH HISTORY: NOT ESTABLISHED.**
This is an intentional evidence statement, not a failed accounting check. The
output should be used as a transparent scenario framework until more history or
future actual-versus-forecast evidence becomes available.
