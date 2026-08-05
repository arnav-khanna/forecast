# Contributing

Thanks for improving Prediction Model. Contributions should keep the project
auditable, privacy-conscious, and financially coherent.

## Before you start

- Do not commit confidential workbooks, generated forecasts, customer data,
  credentials, or personal information.
- Use an issue to discuss material behavioural or model-policy changes before
  implementing them.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

The repository requires Python 3.9 or newer and has no runtime third-party
dependencies.

```bash
cd model
python3 -m unittest discover -s tests -v
```

The engine uses the sibling `parser/` directory for XLSX parsing. Run commands
from `model/` so `../parser/mis_to_json.py` is available.

## Change requirements

1. Keep source lineage and blank-versus-zero semantics intact.
2. Forecast only independent reported inputs; reconstruct calculated rows from
   the dependency graph.
3. Preserve entity isolation, source-unit validation, and accounting checks.
4. Add or update focused tests for every behavioural change.
5. Update `model/changelog.md` and `model/formal_check.md` with the outcome and
   verification evidence.
6. Update relevant documentation, including examples and limitations.

## Pull requests

- Keep pull requests small and explain the user-facing impact.
- Include the command or tests used for verification.
- Call out any change to source compatibility, fiscal calendars, scenario
  policy, or predictive confidence.
- Do not describe accounting reconciliation as proof of forecast accuracy.

## Reporting issues

Use the issue forms for bugs and feature proposals. For security concerns, use
the private reporting process in [SECURITY.md](SECURITY.md).
