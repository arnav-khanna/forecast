# Contributions and change requests

Forecast Studio is proprietary software owned by Arnav Khanna. External code
contributions, forks containing changes, and pull requests are not permitted
without the owner's prior written permission. See [LICENSE](LICENSE).

## Before you start

- Do not commit confidential workbooks, generated forecasts, customer data,
  credentials, or personal information.
- Use an issue to report reproducible bugs or to request permission for a
  proposed change. Do not submit code, patches, or modified copies without
  written approval from Arnav Khanna.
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

## Owner-authorised changes

1. Keep source lineage and blank-versus-zero semantics intact.
2. Forecast only independent reported inputs; reconstruct calculated rows from
   the dependency graph.
3. Preserve entity isolation, source-unit validation, and accounting checks.
4. Add or update focused tests for every behavioural change.
5. Update `model/changelog.md` and `model/formal_check.md` with the outcome and
   verification evidence.
6. Update relevant documentation, including examples and limitations.

## Pull requests

Only Arnav Khanna or a contributor with their prior written permission may
submit or merge a pull request. Authorised pull requests must keep changes
small, include verification evidence, and call out any change to source
compatibility, fiscal calendars, scenario policy, or predictive confidence.

## Reporting issues

Use the issue forms for bugs and feature proposals. For security concerns, use
the private reporting process in [SECURITY.md](SECURITY.md).
