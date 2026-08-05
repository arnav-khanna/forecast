# How the forecast figures are calculated

This dashboard does not invent a single fixed growth rate. It sends the uploaded MIS workbooks to the existing forecasting engine, which produces a monthly, accounting-reconciled forecast and then rolls the monthly values into financial-year totals.

## 1. Source acceptance and preparation

The engine accepts only `.xlsx` workbooks that the project parser can map into its standard MIS structure. Before modelling, it verifies that the submitted files for one entity have compatible currency, unit, accounting scope, and fiscal-calendar metadata.

Monthly forecasting is refused when the workbook's monthly values were synthetically allocated from an annual total. That distinction prevents an annual number from being treated as twelve independent observations.

For every accepted workbook, the parser preserves:

- reported monthly values and their units;
- formula-derived rows and their accounting formulas;
- the company fiscal-year start month; and
- source and row lineage used for the output checks.

## 2. What is forecast directly

The engine classifies every MIS row. Reported inputs—such as sales, costs, and operating expenses—are forecast directly. Formula-derived rows are not independently guessed: they are rebuilt from the preserved accounting formulas after their drivers have been forecast.

For example, a gross-margin or EBITDA row is recomputed from its forecast drivers. This ensures that monthly and annual subtotals reconcile to the supplied spreadsheet logic.

If a reported input has no history, it is explicitly marked as an assumed-zero, low-confidence item so that the accounting formula remains computable. It is not represented as evidence that the business historically reported zero.

## 3. Candidate models and selection

For each direct-input series, the engine considers only methods justified by the available history and the row type. The candidate set can include:

- last reported value, historical mean, and moving average;
- linear trend, Holt linear trend, and damped Holt trend;
- seasonal-naive and additive ETS models only when at least 24 observed months are available;
- ratio-to-sales and sales-regression models for eligible cost rows when a sales driver is available; and
- occurrence/severity modelling for eligible intermittent costs.

Each eligible method is tested with rolling historical holdouts at feasible 1-, 3-, 6-, 12-, and 24-month horizons. Candidates that cannot be trained or tested safely are excluded. The adaptive ensemble combines the valid candidates using their rolling-origin forecast error, with a naïve-baseline floor. The forecast workbook records the selected method, components, backtest evidence, WAPE, and confidence by line item.

If no candidate can produce usable evidence, the engine falls back to the last reported value and labels the line as low evidence.

## 4. Sales calibration and growth guardrails

The raw statistical sales projection is retained as the aggressive scenario. The base and conservative scenarios are calibrated against observed operating scale and explicit guardrails.

For short histories (fewer than three completed annual cycles), the base anchor is the complete trailing 12-month sales total. The engine intentionally does not use a recent exit month annualised to twelve months, because a seasonal high month can otherwise inflate a multi-year plan.

With exactly one full annual cycle and no confirmed structural break, growth-led mode may blend 25% of the raw statistical projection into the base target. With more history, model influence increases only when backtests and trend tests show evidence beyond stable baselines.

Default caps include:

| Guardrail | Base case | Conservative case |
| --- | ---: | ---: |
| First-year sales growth cap | 100% | 75% |
| Later-year sales growth cap | 40% | 20% |
| Month-to-month sales growth cap | 4% | 2.5% |
| Cost-ratio efficiency improvement cap | 10% | 5% |
| Fixed-cost annual growth floor | 5% | 8% |
| Gross-margin expansion cap | 2.5 percentage points | 1 percentage point |

The engine preserves the seasonal monthly shape where a complete observed annual profile is available, scaling that shape to the calibrated annual target. Therefore annual growth and monthly seasonality are controlled separately.

## 5. Scenarios, intervals, and checks

After direct values are forecast, the engine creates three scenarios:

- **Conservative:** a downside sales target and stricter operating guardrails.
- **Base:** the evidence-weighted, calibrated planning case.
- **Aggressive:** the raw statistical projection, unless a user-supplied annual sales-growth assumption is used.

The model applies non-negativity rules to ordinary revenue and cost inputs and any configured ratio bounds. It then reconstructs formulas and validates that forecast periods are contiguous, formula rows reconcile each month, and fiscal-year totals equal the sum of their included forecast months.

Confidence intervals are calculated for material lines from the model residual scale, widened over time and for missing history. They are decision-support ranges, not guarantees.

## 6. Reading the dashboard numbers

The dashboard shows the Base forecast by fiscal year for Sales (Gross), Total Sales, Gross Margin, EBITDA, and Profit Before Tax. A fiscal-year column is the sum of forecast months belonging to that fiscal year within the selected 12-, 24-, or 36-month horizon. If a horizon begins or ends mid-year, that column is a partial fiscal-year forecast and is labelled accordingly in the downloaded workbook.

The three scenario cards compare only the first twelve forecast months. They are not a replacement for the financial-year table when you choose 24 or 36 months.

For full line-item detail, assumption sources, model selection, backtests, intervals, reconciliation checks, and review flags, download the output Excel workbook.

## Limitations

A forecast is conditional on the supplied MIS history, correctly classified rows, and the stated assumptions. Sparse history, missing inputs, structural breaks, or a change in business model reduce the reliability of extrapolation. The dashboard and workbook surface those conditions as confidence levels, warnings, and review items; they should be reviewed before using the forecast for financing or operating commitments.
