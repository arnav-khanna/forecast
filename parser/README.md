# MIS P&L Excel-to-JSON Parser

Convert the fixed MIS Profit & Loss workbook into finance-ready, auditable
JSON—without Excel automation or third-party Python packages.

The parser is designed for the supplied P&L template. The workbook layout,
line items, formulas, and periods remain consistent; monthly input values can
change from one workbook to the next.

## Highlights

- Produces a finance-focused P&L statement grouped into revenue, COGS,
  contribution margins, operating expenses, EBITDA, PBT, and memorandum data.
- Calculates the template's arithmetic, `SUM`, and `IFERROR` formulas,
  including shared Excel formulas.
- Detects and preserves source units such as `INR_lakhs`, `INR_crore`,
  `USD_millions`, and `percent`; it does not silently convert currencies.
- Records source frequency and whether monthly observations are genuine or
  synthetic allocations derived from annual figures.
- Provides stable, unique line-item IDs and points every item back to its Excel
  source row.
- Preserves a complete `workbookMap` for auditability: every used-range cell,
  formula, coordinate, merged range, and blank/zero/calculated status.
- Retains populated unlabeled rows as `unlabelled_row_<excel-row>` with an
  `unresolved` classification instead of silently dropping them.

## Repository layout

```text
parser/
├── input/                 # Place completed MIS workbooks here
│   └── MIS_Filled_Sample.xlsx
├── output/                # Generated JSON files
│   └── output.json
├── template/              # Blank reference workbook
│   └── MIS.xlsx
├── mis_to_json.py         # Parser entry point
└── README.md
```

## Requirements

- Python 3.9 or later
- An `.xlsx` workbook that follows the supplied MIS P&L template

No packages need to be installed.

## Quick start

From the `parser` directory:

```bash
python3 mis_to_json.py input/MIS_Filled_Sample.xlsx --output output/output.json
```

To parse an MIS file from any location:

```bash
python3 mis_to_json.py "/full/path/to/MIS.xlsx" --output "/full/path/to/MIS.json"
```

If `--output` is omitted, the JSON file is created beside the input workbook
with the same base filename.

## Output structure

The JSON has two complementary layers:

```text
financialStatements.profitAndLoss  Finance-friendly data for analysis and APIs
workbookMap                         Cell-level source map for traceability
```

The primary P&L object includes report metadata, monthly periods, the annual
period, key metrics, and grouped line items. A line item looks like this:

```json
{
  "id": "ebitda_amount",
  "label": "EBITDA",
  "section": "Operating Expenses and EBITDA",
  "unit": "INR_lakhs",
  "sourceExcelRow": 41,
  "monthlyValues": { "Apr-25": 6.7 },
  "annualValue": 160.2,
  "annualFormula": "=SUM(C41:N41)",
  "calculated": true
}
```

Percentage rows are emitted in human-readable percentage points—for example,
`53.8562` means **53.8562%**. Their original Excel ratio is retained in
`rawRatioByPeriod` and `annualRawRatio`.

Each monthly value also has a status in `inputStatusByPeriod`:

| Status | Meaning |
| --- | --- |
| `reported_value` | A numeric or text value was entered in Excel. |
| `reported_zero` | Excel contains an explicit zero. |
| `blank` | No value was entered. |
| `formula_calculated` | The parser calculated an Excel formula. |
| `synthetic_allocated` | A non-formula value is a proportional allocation from an annual source and is not genuine monthly history. |
| `not_separately_disclosed` | The source did not separately disclose the line; a zero placeholder is not a reported operating zero. |

Statement metadata includes `currency`, `primaryUnit`, `memorandumUnit`,
`sourceDataFrequency`, `historyObservationType`,
`monthlyObservationsEligibleForForecasting`, `sourceUnitNote`, and
`sourceReference`. Downstream monthly models should reject records whose
`historyObservationType` is `synthetic_allocated`.

When a source note states that Sales is genuine monthly history while other P&L
rows are synthetic reconciled estimates, the parser emits
`forecastScope: sales_only`. It marks Sales as `forecastEligible: true` and
the remaining lines as `synthetic_estimate`; a downstream model must exclude
those estimates from forecasting rather than presenting them as actual costs.

## Supported formula patterns

The fixed template uses and the parser supports:

- Addition and subtraction
- Multiplication and division
- `SUM(range)`
- `IFERROR(expression, "")`
- Shared formulas copied across months

For formulas outside this template, the parser retains the formula and uses
Excel's cached value when present.

## Scope and safeguards

This is a template-specific parser, not a generic Excel formula engine. Keep
the P&L sheet structure and formula patterns consistent with
`template/MIS.xlsx`. The parser never modifies the source workbook; it only
reads the file and writes JSON to the selected destination.

## Development and community

Use the non-confidential sample fixture for local smoke tests:

```bash
python3 mis_to_json.py input/MIS_Filled_Sample.xlsx --output /tmp/parser-output.json
```

Repository-wide contribution, security, support, and architecture guidance is
available in the root [development guide](../docs/DEVELOPMENT.md),
[contribution guide](../CONTRIBUTING.md), [security policy](../SECURITY.md),
and [architecture](../docs/ARCHITECTURE.md). Do not commit confidential
workbooks or generated customer data.

## License

This component is subject to the repository's proprietary
[non-commercial, no-modifications licence](../LICENSE). Commercial use,
redistribution, and code changes require Arnav Khanna's prior written
permission.
