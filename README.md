# Prediction Model

An auditable financial-forecasting project for monthly Profit & Loss workbooks.
It pairs a structured XLSX-to-JSON parser with a dependency-aware forecasting
engine that forecasts reported inputs and reconstructs calculated financial
rows from their accounting formulas.

## Repository layout

```text
prediction_model/
├── parser/                 # XLSX → finance-ready JSON extraction
│   ├── mis_to_json.py
│   ├── input/              # Local input examples; do not publish confidential data
│   └── README.md
├── model/                  # Financial Forecasting Engine
│   ├── financial_forecasting/
│   ├── tests/
│   ├── README.md
│   └── pyproject.toml
└── .github/                # CI, issue forms, and pull-request template
```

## Quick start

Use Python 3.9 or newer. The forecasting engine has no runtime third-party
dependencies.

```bash
cd model
python3 -m financial_forecasting \
  ../parser/input/MIS_Filled_Sample.xlsx \
  --entity-id company_001 \
  --horizon 12 \
  --output-dir outputs
```

See the [forecasting-engine documentation](model/README.md) for model design,
input semantics, scenario policy, output structure, and command-line options.
See the [parser documentation](parser/README.md) for supported workbook format
and JSON output.

## Quality and safety

- Source lineage is retained down to workbook, sheet, row, and cell.
- Synthetic monthly allocations from annual reports are rejected for monthly
  forecasting.
- Forecasted direct inputs are reconciled through workbook formulas; accounting
  checks do not imply future predictive accuracy.
- Never commit confidential workbooks, forecast outputs, credentials, or
  personally identifiable data.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request.
Participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md). For
security issues, follow [SECURITY.md](SECURITY.md) rather than opening a public
issue.

## License

This project is released under the [MIT License](LICENSE).
