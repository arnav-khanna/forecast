# Changelog

All notable changes to the prediction model are documented here. The format is
based on Keep a Changelog.

## [Unreleased]

### Added

- Recorded the repository's proprietary Arnav Khanna licence, which permits
  only unmodified, private, internal, non-commercial evaluation. Commercial
  use, redistribution, and modifications require written permission.
- Added repository-root project guidance covering contribution, conduct,
  security, and support; a project overview; editor and
  binary-file attributes; issue forms; pull-request checklist; Dependabot; and
  a Python 3.9/3.11/3.13 CI workflow.
- Added privacy-oriented root ignore rules that prevent accidental publication
  of XLS/XLSX financial source material while retaining the parser template
  fixture intentionally.

## [0.5.2] - 2026-08-04

### Fixed

- Allowed a documented fiscal-calendar transition across otherwise compatible
  source files. The model now retains every source calendar and selects the
  most recent source's calendar for forecast-year presentation.
- Kept the fail-closed checks for currency, primary/memorandum unit, and
  forecast-scope mismatches; only fiscal-calendar differences are reconciled.

## [0.5.1] - 2026-08-04

### Changed

- Made cautious ensemble-led growth the default Base calibration for exactly
  one complete annual cycle, so ordinary 12- and 24-month commands no longer
  return a copied annual total when the ensemble forecasts growth.
- Added `--evidence-first` to select the prior level-led one-cycle baseline.
  A manual `--sales-growth` assumption remains authoritative.

## [0.5.0] - 2026-08-04

### Added

- Added `--growth-led` calibration for a requested growth-led Base case with
  exactly one complete genuine annual cycle. It blends 25% of the raw,
  rolling-origin ensemble target into the trailing-year anchor, rather than
  injecting a fixed growth rate.
- Recorded the selected mode and one-cycle blend weight in JSON and the Growth
  Design worksheet.

### Verified

- Added 12- and 24-month regressions proving the growth-led Base target stays
  between the history anchor and raw aggressive target, preserves monthly
  seasonal shares, and has a higher second-year total when supported by the
  raw path.

## [0.4.9] - 2026-08-04

### Fixed

- Replaced the mechanically declining short-history monthly Sales path with
  seasonal-profile allocation. Each forecast annual total is now spread across
  months using the latest complete observed year’s month shares.
- Prevented a high December actual from forcing every following month lower
  merely to reconcile to a level annual target. The geometric monthly path is
  retained only as a no-profile fallback.

### Verified

- Added profile-preservation regressions for both the standard fixture and
  Rossmann’s 12- and 24-month forecast blocks.

## [0.4.8] - 2026-08-04

### Added

- An evidence-gated growth-led base case for 12–24 month histories. It uses
  only trend candidates that outperform stable baselines in months 4–12
  rolling-origin tests and have a confirmed strong trend.
- A learned trend-growth weight driven by relative WAPE skill, test coverage,
  and history depth, capped at 50%. More consistent data increases influence;
  weak or declining histories receive no unsupported growth uplift.

### Verified

- Added regression coverage proving learned trend weight increases from 12 to
  24 months when the same trend evidence remains strong, and that Rossmann
  rejects the growth gate because its trend models underperform stable models.

## [0.4.7] - 2026-08-04

### Improved

- Redesigned 12–36 month Sales calibration for one- and two-year histories.
  The base case now anchors to the complete trailing 12-month total instead of
  annualising a potentially seasonal final month.
- Added annual-cycle evidence weighting: no annual model uplift after one
  completed cycle, half-weighted uplift after two, and full weight only after
  three or more completed cycles.
- Enabled a leakage-safe seasonal-naive annual holdout during backtesting: it
  trains on one completed cycle only inside a fold, while final seasonal model
  eligibility still requires two completed cycles.

### Verified

- Added a Rossmann 2013→2014 held-out annual-total regression with less than
  2% error, plus seasonal backtest and two-cycle ensemble coverage.

## [0.4.6] - 2026-08-04

### Changed

- Restored the original Sales forecasting pipeline as the default for every
  eligible history length: candidate selection, rolling-origin backtesting,
  and horizon-specific adaptive-ensemble weighting now determine the raw path.
- Removed the deterministic post-year-one Sales priors that had replaced the
  model-selected path for one- and multi-cycle horizons.
- Retained the existing evidence-weighted run-rate calibration and transparent
  safety caps as guardrails; they do not prescribe a target growth rate.
- Updated the Rossmann regression coverage, plan, formal check, README, and
  package version to describe and verify the restored behavior.

## [0.4.5] - 2026-08-04

### Added

- A transparent long-horizon Sales growth prior: 3% base, 0% conservative, and
  8% aggressive for post-year-one single-cycle forecasts.
- A gradual reversion of multi-cycle long-horizon Sales growth toward the 3%
  base prior, rather than mechanically decaying the annual growth rate to zero.

### Changed

- The one-cycle first forecast year remains an unchanged seasonal-profile
  baseline, preserving the Rossmann 2013→2014 holdout validation; only later
  years receive the explicit long-horizon prior.
- Scenario descriptions, diagnostics, and guardrails now disclose the
  long-horizon planning assumptions.

## [0.4.4] - 2026-08-04

### Added

- Source-specific fiscal-calendar inference using the declared fiscal period
  and the source workbook’s monthly dates, with the selected start month and
  evidence recorded in JSON and the Summary sheet.

### Fixed

- Corrected Rossmann from the hard-coded Apr–Mar convention to its declared
  Jan–Dec fiscal year: FY14 and FY15 are now full comparable periods, while
  FY16 is correctly identified as the Jan–Jun partial period.
- Applied the selected fiscal calendar consistently to annual summaries,
  reconciliation checks, Forecast columns, and Scenarios comparisons.

## [0.4.3] - 2026-08-04

### Changed

- Long-horizon Forecast and Scenarios sheets now compare only complete
  12-month fiscal years. The next-12-month and full-horizon totals remain the
  primary decision blocks.
- Partial fiscal periods at the beginning or end of a custom forecast horizon
  remain in `forecast.json` for audit but are explicitly excluded from the
  comparable fiscal-year workbook columns and blocks.

### Fixed

- Prevented a three-month fiscal stub from appearing as a low full-year result
  beside complete fiscal years in a 30-month forecast.
- Added initial long-horizon coverage to prevent incomplete fiscal groups from
  being displayed as comparable annual results.

## [0.4.2] - 2026-08-04

### Added

- One-cycle seasonal-persistence Sales forecasting for a 12-month history that
  lacks a confirmed strong trend. The base repeats the observed month profile;
  conservative and aggressive cases apply transparent −5%/+5% levels.
- A Rossmann 2013→2014 holdout regression: the base forecast is the 2013
  annual total and is within 2% of the supplied 2014 actual total.

### Changed

- Twelve-month Forecast and Scenarios sheets now show only `Next 12 Months
  Total`; partial fiscal-year columns and blocks are omitted from the workbook.
- One-cycle Summary and Growth Design language now identifies seasonal
  persistence rather than calling the scenario a raw statistical extrapolation.

### Fixed

- Removed the misleading appearance of two forecast years when the requested
  horizon is exactly 12 months.
- Prevented short, flat/noisy histories from turning a high exit month into an
  unsupported annual-growth forecast.

## [0.4.1] - 2026-08-04

### Added

- Detection of non-currency operational units, including
  `recorded_sales_units`.
- A `sales_only` route for workbooks that explicitly identify Sales as genuine
  monthly history and all other P&L lines as synthetic reconciled estimates.
- Source-level `forecastEligible` flags and a `synthetic_estimate` value status
  for excluded source rows.
- Three-workbook, 36-month Corporación regression coverage for unit detection,
  Sales-only lineage, controls, and workbook scope disclosures.

### Changed

- Sales-only workbooks now use Sales-specific titles, headers, forecast-window
  labels, and dynamic operational-unit widths.
- Summary limitations are now data-driven: they do not claim blank or
  unresolved rows when those rows are outside the forecast scope.

### Fixed

- Added support for source notes using `Unit:` instead of only `Figures in`.
- Prevented explicit synthetic P&L estimates from being modeled alongside
  genuine monthly Sales data.

## [0.4.0] - 2026-08-04

### Added

- Parser-to-model source metadata for currency, primary/memorandum units,
  source frequency, observation type, source note, and source reference.
- `synthetic_allocated` and `not_separately_disclosed` value statuses.
- Formula-reconstructed `nextTwelveMonthsSummaries` and
  `forecastHorizonSummaries` for conservative, base, and aggressive scenarios.
- Source-unit, complete-horizon, next-12-month, and full-horizon scenario-
  ordering controls covering key amounts and margins in every scenario.
- Regression coverage for USD retailer metadata, absent-disclosure zeros,
  ineligible retailer rejection, source-unit mismatches, cross-fiscal
  aggregation, exported workbook structure, and artifact-free CLI rejection.

### Changed

- Summary and Scenarios now use complete next-12-month totals for decision use;
  partial fiscal-year buckets remain presentation roll-ups only.
- Forecast now places `Next 12 Months Total` before fiscal-year columns and adds
  a full-horizon total when the configured horizon exceeds 12 months.
- Workbooks show source units dynamically instead of assuming INR lakhs/crore.
- Checks now distinguish overall model controls from source/horizon,
  predictive-evidence, and business-plausibility statuses.
- Package version advanced to 0.4.0 and the automated suite expanded to 68
  tests.

### Fixed

- Prevented forecasts ending in a different fiscal year from being reported as
  only the first partial fiscal-year bucket.
- Prevented USD-millions retailer inputs from being relabeled or converted as
  INR lakhs/crore.
- Prevented proportional monthly allocations of annual filings from being
  treated as genuine monthly observations, backtested, or exported as a model.
- Prevented absent public-company disclosures represented by zero-filled rows
  from being described as reported operating zeroes.

## [0.3.0] - 2026-08-04

### Added

- Evidence-weighted Sales calibration using recent-quarter and exit-month
  run-rate anchors, history depth, and naïve-relative backtest skill.
- Model-specific minimum training windows plus test-observation and horizon
  coverage in rolling-origin diagnostics.
- Separate strong-trend, growth-acceleration, detrended level-shift,
  variance-shift, and confirmed-structural-break indicators.
- First-12-month pre-guardrail, post-guardrail, and adjustment totals for every
  directly forecast line item.
- Repeatable `--annual-assumption LINE_ITEM=AMOUNT` management inputs for blank
  finance, certification, and miscellaneous-cost rows.
- `Growth Design` worksheet documenting anchors, weights, scenario targets,
  annual-versus-monthly interpretation, and the monthly Sales path.
- Regression tests for calibration identities, model-specific folds, trend and
  break separation, manual assumptions, PBT flow-through, CLI parsing, and the
  eight-sheet workbook.

### Changed

- First-year caps are ceilings rather than automatic targets. On the current
  fixture the base is driven primarily by the observed run-rate, while the raw
  projection receives only its evidence-supported weight.
- Current-fixture FY27 Sales is ₹724.00 lakh conservative, ₹842.38 lakh base,
  and ₹1,230.35 lakh raw/aggressive; base monthly growth is approximately 0.49%.
- Later-year growth ceilings decay from calibrated prior-year growth using
  explicit scenario persistence factors.
- Sales backtest evidence now starts after the selected model's eight-month
  minimum and uses six valid folds on the 12-month fixture.
- Diagnostics now show policy adjustments and distinguish normal business
  momentum from a confirmed regime break.
- Excel reporting expanded from seven to eight review sheets.
- Package version advanced to 0.3.0 and the automated suite expanded to 62
  tests.

## [0.2.0] - 2026-08-04

### Added

- `ForecastPolicy` and `ScenarioPlanner` as a separate business-plausibility
  layer over the statistical forecasting layer.
- Annual and monthly Sales growth caps, later-year growth caps, cost-ratio
  efficiency limits, fixed-cost growth floors, and Gross Margin expansion caps.
- Explicit accounting, predictive-validation, and business-plausibility
  statuses in JSON and Excel.
- Per-line forecast status, confidence, training-history length, backtest
  window, selected metrics, naïve-baseline comparison, structural-break flag,
  smoothness warning, assumptions, and driver constraints.
- Scenario-specific plausibility checks for Sales growth and Gross Margin
  expansion.
- Summary, Scenarios, Diagnostics, Intervals, and Assumptions workbook sheets.
- Regression coverage for scenario calibration, blank-input semantics,
  unresolved-row preservation, policy validation, user growth assumptions, and
  zero-valued revenue classification.

### Changed

- The unguardrailed statistical projection is now the aggressive scenario by
  default; base and conservative scenarios are calibrated management cases.
- FY27 Sales Gross on the real fixture is framed as approximately ₹803 lakh
  conservative, ₹918 lakh base, and ₹1,157 lakh aggressive.
- The Checks sheet now says `ACCOUNTING STATUS: PASS`, `PREDICTIVE VALIDATION:
  NOT ESTABLISHED`, and `BUSINESS PLAUSIBILITY: REVIEW REQUIRED` instead of
  presenting one ambiguous model PASS.
- Excel reporting expanded from two sheets to seven sheets and now exposes
  backtests, confidence intervals, assumptions, scenarios, and constraints.
- Package version advanced to 0.2.0 and the automated suite expanded to 56
  tests.

### Fixed

- Blank Miscellaneous Expenses, Interest / Finance Cost, and Certification
  Charges now carry `assumed_zero_due_to_no_history` and low confidence rather
  than appearing to be reported zeroes.
- `unlabelled_row_36` now carries its last value of 2 into monthly forecasts and
  annual summaries while remaining excluded from accounting formulas.
- Zero-valued revenue rows remain classified as revenue instead of being
  misclassified as intermittent cost.
- Long Checks-sheet status labels and the contiguous-period evidence are now
  legible in rendered workbooks.

## [0.1.0] - 2026-08-04

### Added

- Parser-integrated forecasting architecture and phased `PLAN.md`.
- Typed contracts for canonical observations, merge conflicts, dependency
  nodes, time series, profiles, metrics, forecasts, adjustments, and checks.
- `ParserAdapter` supporting both XLSX inputs through the existing sibling
  parser and parser-generated JSON inputs.
- Canonical monthly mapping with source workbook/sheet/cell lineage, reporting
  basis, formulas, units, and value statuses.
- Entity-safe chronological history merging with basis priority, overlap
  resolution, conflicting-actual warnings, missing-month detection, and unit
  normalization.
- Formula dependency DAG, safe formula evaluator, topological reconstruction,
  and cycle rejection.
- Configurable business-behavior classification for revenue, variable,
  semi-variable, fixed, intermittent, event-driven, ratio, and unknown rows.
- Series profiling and leakage-safe time-series, calendar, driver, and
  data-quality features.
- Baseline models: last value, historical mean, and moving average.
- Trend models: linear trend, Holt linear, and damped Holt.
- Seasonal models: annual seasonal naïve and additive ETS/Holt-Winters.
- Driver models: cost-to-Sales ratio and linear Sales regression.
- Intermittent occurrence-probability × severity model.
- History-aware model eligibility that blocks annual seasonality before 24
  observed months.
- Rolling-origin backtesting with MAE, RMSE, WAPE, MASE, and bias.
- Horizon-specific adaptive ensemble weights and baseline-weight floor.
- Sales-first direct-input forecasting and formula-driven P&L reconstruction.
- Configurable Sales-growth override.
- Base, conservative, and aggressive scenarios.
- Widening 80% and 95% forecast intervals.
- Non-negativity and ratio constraints with a complete adjustment log.
- Formula, contiguous-period, and annual-total reconciliation checks.
- JSON export with full models, metrics, lineage, warnings, and assumptions.
- Formula-backed Excel export with Forecast and Checks sheets.
- CLI supporting one or more XLSX/parser-JSON inputs and 1–60 month horizons.
- 45 automated unit and integration tests using blank and populated parser
  workbooks.
- GitHub-ready README, contribution policy, security policy, and formal
  verification dossier.

### Changed

- Established `../parser/mis_to_json.py` as the single authoritative workbook
  parsing boundary; no XLSX parsing logic is duplicated in `model/`.
- Derived P&L rows are always reconstructed instead of forecast independently.
- Excel title and note bands are merged to prevent clipping; line items follow
  source P&L row order; identifier/label/section columns are widened; verbose
  Checks fields use wrapped formatting.
- CLI failure paths now have explicit nonzero-exit regression coverage.

### Fixed

- Prevented annual totals from entering monthly histories.
- Prevented different entity histories from merging.
- Prevented lower-priority forecast/budget overlaps from overriding actuals.
- Prevented duplicate actual conflicts from being silently hidden.
- Prevented annual seasonal models from fitting insufficient history.
- Prevented ensemble weights from excluding all baseline influence.
- Prevented EBITDA, PBT, percentages, and memorandum rows from drifting away
  from accounting formulas.
